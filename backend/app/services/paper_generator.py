"""智能组卷引擎（四步拆分架构）。

流程规范：
1. plan（预检）：
   - 过滤有效题目与禁含知识点；
   - 统计各题型、难度及必含知识点可用题量；
   - 预检硬约束是否可满足，若不可满足抛出 ConstraintUnsatisfiableError，包含明确结构化缺失原因；
2. generate（选题）：
   - 支持固定随机种子（seed）以实现复现；
   - 优先在对应题型内选择必含知识点题目（兼顾禁含与全局去重）；
   - 按难度分布比例分桶抽取题目；
   - 严格全局去重，候选不足时仅在同题型邻近难度中补充，绝不产生重复题；
3. validate（复核）：
   - 卷内题目 ID 全局唯一（0 重复）；
   - 各题型数量 100% 符合设定；
   - 必含知识点 100% 覆盖；
   - 禁含知识点 0 违规；
   - 复核失败绝不保存残卷；
4. persist（持久化）：
   - 支持按题型赋分（type_scores）或按设定总分分摊；
   - 自动生成大题中文区段（如 一、单项选择题，二、填空题 等）；
   - 写入 Paper 主表及 PaperQuestion 快照（题干、答案、解析、选项）。
"""

from __future__ import annotations

import random
from collections import Counter, defaultdict
from collections.abc import Iterator
from decimal import Decimal
from typing import Any

from sqlmodel import Session, select

from app.models.paper import Paper, PaperQuestion, PaperStatus
from app.models.question import Question, QuestionKnowledge, QuestionType
from app.services.paper_snapshot import capture_paper_snapshots


class ConstraintUnsatisfiableError(Exception):
    """组卷约束无法满足异常，携带结构化缺失详情。"""

    def __init__(
        self,
        message: str,
        missing_types: dict[str, dict[str, int]] | None = None,
        missing_required_kps: list[int] | None = None,
        detail_dict: dict[str, Any] | None = None,
    ):
        super().__init__(message)
        self.message = message
        self.missing_types = missing_types or {}
        self.missing_required_kps = missing_required_kps or []
        self.detail_dict = detail_dict or {}

    def to_dict(self) -> dict[str, Any]:
        return {
            "error": "constraint_unsatisfiable",
            "message": self.message,
            "missing_types": self.missing_types,
            "missing_required_kps": self.missing_required_kps,
            **self.detail_dict,
        }


SECTION_NAMES: dict[str, str] = {
    QuestionType.CHOICE_SINGLE.value: "一、单项选择题",
    QuestionType.CHOICE_MULTI.value: "二、多项选择题",
    QuestionType.FILL.value: "三、填空题",
    QuestionType.JUDGE.value: "四、判断题",
    QuestionType.SOLUTION.value: "五、解答题",
    QuestionType.PROOF.value: "六、证明题",
}

SECTION_SORT_ORDER: dict[str, int] = {
    QuestionType.CHOICE_SINGLE.value: 1,
    QuestionType.CHOICE_MULTI.value: 2,
    QuestionType.FILL.value: 3,
    QuestionType.JUDGE.value: 4,
    QuestionType.SOLUTION.value: 5,
    QuestionType.PROOF.value: 6,
}


def plan_paper_generation(session: Session, constraint: dict[str, Any]) -> dict[str, Any]:
    """第一阶段：统计可用候选并预检硬约束。若无法满足则提前报错。"""
    type_dist = constraint.get("type_distribution", {})
    difficulty_ratio = constraint.get("difficulty_ratio", {})
    required_kps = list(constraint.get("required_kps", []))
    forbidden_kps = list(constraint.get("forbidden_kps", []))

    # 1. 题型参数基础校验
    valid_qtypes = {e.value for e in QuestionType}
    requested_types = {t: int(c) for t, c in type_dist.items() if t in valid_qtypes and int(c) > 0}
    if not requested_types:
        raise ConstraintUnsatisfiableError("组卷必须至少指定一种题型及其数量")

    eligible = (
        Question.is_active.is_(True),
        Question.question_type.in_([QuestionType(t) for t in requested_types]),
    )
    all_qs = session.exec(select(Question).where(*eligible).order_by(Question.id)).all()
    q_to_kps: dict[int, set[int]] = {q.id: set() for q in all_qs}
    if all_qs and (required_kps or forbidden_kps):
        qk_rows = session.exec(
            select(QuestionKnowledge.question_id, QuestionKnowledge.knowledge_point_id)
            .join(Question, QuestionKnowledge.question_id == Question.id)
            .where(
                *eligible,
                QuestionKnowledge.knowledge_point_id.in_(set(required_kps) | set(forbidden_kps)),
            )
        ).all()
        for q_id, kp_id in qk_rows:
            q_to_kps[q_id].add(kp_id)

    # 过滤包含禁含知识点的题目
    forbidden_set = set(forbidden_kps)
    available_qs = [q for q in all_qs if q_to_kps[q.id].isdisjoint(forbidden_set)]

    # 4. 按 (题型, 难度) 分桶
    buckets: dict[tuple[str, int], list[Question]] = {}
    type_available_counts: dict[str, int] = {t: 0 for t in requested_types}
    for q in available_qs:
        qt = q.question_type.value
        buckets.setdefault((qt, q.difficulty), []).append(q)
        type_available_counts[qt] += 1

    # 5. 校验各题型总题量是否足够
    missing_types: dict[str, dict[str, int]] = {}
    for qt, needed in requested_types.items():
        avail = type_available_counts.get(qt, 0)
        if avail < needed:
            missing_types[qt] = {
                "needed": needed,
                "available": avail,
                "shortage": needed - avail,
            }

    # 6. 校验每个必含知识点是否至少在候选库中存在未被禁含的题目
    available_kps = set()
    for q in available_qs:
        available_kps.update(q_to_kps[q.id])
    missing_required_kps = sorted(set(required_kps) - available_kps)

    if missing_types or missing_required_kps:
        error_reasons = []
        if missing_types:
            for qt, info in missing_types.items():
                error_reasons.append(
                    f"题型[{qt}]题量不足（需要 {info['needed']} 题，当前仅可用 {info['available']} 题，缺少 {info['shortage']} 题）"
                )
        if missing_required_kps:
            error_reasons.append(
                f"必含知识点 ID {missing_required_kps} 在当前可用题库（已剔除禁含知识点）中无任何可用题目"
            )
        raise ConstraintUnsatisfiableError(
            message="; ".join(error_reasons),
            missing_types=missing_types,
            missing_required_kps=missing_required_kps,
        )

    return {
        "requested_types": requested_types,
        "difficulty_ratio": difficulty_ratio,
        "required_kps": required_kps,
        "forbidden_kps": forbidden_kps,
        "available_qs": available_qs,
        "buckets": buckets,
        "q_to_kps": q_to_kps,
    }


def _find_required_coverage(
    available_qs: list[Question],
    q_to_kps: dict[int, set[int]],
    requested_types: dict[str, int],
    required: frozenset[int],
    rng: random.Random,
) -> list[Question]:
    if not required:
        return []

    type_indices = {kind: idx for idx, kind in enumerate(requested_types)}
    candidates = [q for q in available_qs if not required.isdisjoint(q_to_kps[q.id])]
    rng.shuffle(candidates)
    # 仅搜索不同的覆盖组合；同题型且覆盖相同知识点的题，在硬约束下可以互换。
    by_kp: dict[int, list[tuple[Question, int, frozenset[int]]]] = defaultdict(list)
    seen: set[tuple[int, frozenset[int]]] = set()
    for q in candidates:
        signature = (type_indices[q.question_type.value], required & q_to_kps[q.id])
        if signature in seen:
            continue
        seen.add(signature)
        for kp in signature[1]:
            by_kp[kp].append((q, *signature))

    State = tuple[frozenset[int], tuple[int, ...]]

    def branches(state: State) -> Iterator[tuple[Question, State]]:
        uncovered, slots = state
        fewest = None
        for kp in sorted(uncovered):
            options = [option for option in by_kp[kp] if slots[option[1]] > 0]
            if not options:
                return
            if fewest is None or len(options) < len(fewest):
                fewest = options
        if fewest is not None:
            fewest.sort(key=lambda option: len(uncovered & option[2]), reverse=True)
            for q, type_idx, covered in fewest:
                remaining = slots[:type_idx] + (slots[type_idx] - 1,) + slots[type_idx + 1:]
                yield q, (uncovered - covered, remaining)

    start = (required, tuple(requested_types.values()))
    stack = [(start, branches(start))]
    path: list[Question] = []
    impossible: set[State] = set()
    while stack:
        state, options = stack[-1]
        for q, next_state in options:
            if not next_state[0]:
                return [*path, q]
            if next_state not in impossible:
                path.append(q)
                stack.append((next_state, branches(next_state)))
                break
        else:
            impossible.add(state)
            stack.pop()
            if path:
                path.pop()

    raise ConstraintUnsatisfiableError(
        "各必含知识点均有候选题，但无法在指定题型名额内同时覆盖",
        detail_dict={"conflicting_required_kps": sorted(required)},
    )


def generate_paper_questions(
    plan_data: dict[str, Any],
    seed: int | None = None,
) -> list[Question]:
    """第二阶段：按硬约束与难度比例抽题，严格全局去重。"""
    rng = random.Random(seed)
    requested_types: dict[str, int] = plan_data["requested_types"]
    difficulty_ratio: dict[str, float] = plan_data["difficulty_ratio"]
    buckets: dict[tuple[str, int], list[Question]] = plan_data["buckets"]
    selected = _find_required_coverage(
        plan_data["available_qs"],
        plan_data["q_to_kps"],
        requested_types,
        frozenset(plan_data["required_kps"]),
        rng,
    )
    picked_ids = {q.id for q in selected}
    picked_counts = Counter((q.question_type.value, q.difficulty) for q in selected)

    for qtype, needed_total in requested_types.items():
        remaining = needed_total - sum(picked_counts[qtype, d] for d in range(1, 6))
        if not remaining:
            continue

        pools = {
            d: [q for q in buckets.get((qtype, d), ()) if q.id not in picked_ids]
            for d in range(1, 6)
        }
        for pool in pools.values():
            rng.shuffle(pool)

        targets = _distribute_difficulty_counts(needed_total, difficulty_ratio)
        shortages: list[tuple[int, int]] = []
        for d, target in targets.items():
            wanted = max(0, target - picked_counts[qtype, d])
            pool = pools[d]
            count = min(wanted, len(pool))
            selected.extend(pool.pop() for _ in range(count))
            remaining -= count
            if count < wanted:
                shortages.append((d, wanted - count))

        # 缺桶时优先补最相近难度，只补至原题型名额。
        for d, shortage in shortages:
            for other in sorted(pools, key=lambda value: (abs(value - d), value)):
                count = min(remaining, shortage, len(pools[other]))
                selected.extend(pools[other].pop() for _ in range(count))
                shortage -= count
                remaining -= count
                if not shortage or not remaining:
                    break
            if not remaining:
                break

    return selected


def validate_paper_selection(
    selected: list[Question],
    plan_data: dict[str, Any],
) -> None:
    """第三阶段：生成后复核硬约束（去重、题型数量、必含、禁含）。"""
    # 1. 唯一性复核（0 重复）
    selected_ids = [q.id for q in selected]
    if len(selected_ids) != len(set(selected_ids)):
        raise ConstraintUnsatisfiableError("组卷复核失败：题目存在卷内重复")

    # 2. 题型数量复核
    actual_type_counts = Counter(q.question_type.value for q in selected)
    requested_types: dict[str, int] = plan_data["requested_types"]
    if actual_type_counts != requested_types:
        raise ConstraintUnsatisfiableError(
            f"组卷复核失败：题型数量未达标（要求 {requested_types}，实际 {dict(actual_type_counts)}）"
        )

    # 3. 禁含知识点复核
    q_to_kps = plan_data["q_to_kps"]
    forbidden_set = set(plan_data["forbidden_kps"])
    for q in selected:
        violated = q_to_kps.get(q.id, set()) & forbidden_set
        if violated:
            raise ConstraintUnsatisfiableError(
                f"组卷复核失败：题目 #{q.id} 包含了禁含知识点 {list(violated)}"
            )

    # 4. 必含知识点复核
    covered_kps = set()
    for q in selected:
        covered_kps.update(q_to_kps.get(q.id, set()))
    missing_required = set(plan_data["required_kps"]) - covered_kps
    if missing_required:
        raise ConstraintUnsatisfiableError(
            "组卷复核失败：必含知识点未被全部覆盖",
            missing_required_kps=sorted(missing_required),
        )


def persist_generated_paper(
    session: Session,
    title: str,
    constraint: dict[str, Any],
    selected: list[Question],
    created_by: int | None = None,
    score_strategy: dict[str, float] | None = None,
) -> tuple[Paper, list[PaperQuestion]]:
    """第四阶段：计算分值、分大题段落并保存试卷与快照。"""
    total_score = float(constraint.get("total_score", 100.0))
    duration_minutes = int(constraint.get("duration_minutes", 90))
    type_scores = score_strategy or constraint.get("type_scores") or {}

    # 按大题标准顺序排序：选择题 -> 填空题 -> 解答题，同一大题内按难度升序排序
    def _sort_key(q: Question) -> tuple[int, int, int]:
        order = SECTION_SORT_ORDER.get(q.question_type.value, 99)
        return (order, q.difficulty, q.id or 0)

    sorted_selected = sorted(selected, key=_sort_key)

    # 分配单题分数
    total_questions = len(sorted_selected)
    scores: list[float] = []

    if type_scores:
        scores = [float(type_scores[q.question_type.value]) for q in sorted_selected]
        total_score = float(sum(Decimal(str(score)) for score in scores))
    elif total_questions:
        total = Decimal(str(total_score))
        unit = min(Decimal("0.1"), Decimal(1).scaleb(total.as_tuple().exponent))
        units = int(total / unit)
        while units < total_questions:
            unit /= 10
            units *= 10
        base_units, remainder = divmod(units, total_questions)
        base_score = float(unit * base_units)
        if base_score == 0:
            raise ConstraintUnsatisfiableError("总分太小，无法给所有题目分配正分值")
        scores = (
            [float(unit * (base_units + 1))] * remainder
            + [base_score] * (total_questions - remainder)
        )

    # 1. 保存 Paper 主表
    paper = Paper(
        title=title,
        total_score=total_score,
        duration_minutes=duration_minutes,
        constraint_json=constraint,
        status=PaperStatus.DRAFT,
        question_count=total_questions,
        created_by=created_by,
    )
    session.add(paper)
    session.flush()

    # 2. 保存 PaperQuestion（包含快照字段）
    pq_list: list[PaperQuestion] = []
    for order, (q, s) in enumerate(zip(sorted_selected, scores, strict=True), start=1):
        section_name = SECTION_NAMES.get(q.question_type.value, "其他题型")
        pq = PaperQuestion(
            paper_id=paper.id,
            question_id=q.id,
            section=section_name,
            display_order=order,
            score=s,
            stem_snapshot=q.stem,
        )
        session.add(pq)
        pq_list.append(pq)

    session.flush()
    capture_paper_snapshots(session, list(zip(pq_list, sorted_selected, strict=True)))
    session.flush()
    return paper, pq_list


def generate_paper(
    session: Session,
    title: str,
    constraint: dict[str, Any],
    created_by: int | None = None,
    seed: int | None = None,
    score_strategy: dict[str, float] | None = None,
) -> tuple[Paper, list[PaperQuestion]]:
    """四步拆分主入口函数。"""
    # 1. plan
    plan_data = plan_paper_generation(session, constraint)

    # 2. generate
    selected = generate_paper_questions(plan_data, seed=seed)

    # 3. validate
    validate_paper_selection(selected, plan_data)

    # 4. persist
    return persist_generated_paper(
        session=session,
        title=title,
        constraint=constraint,
        selected=selected,
        created_by=created_by,
        score_strategy=score_strategy,
    )


def _distribute_difficulty_counts(
    total: int, ratio_dict: dict[str, float]
) -> dict[int, int]:
    """根据难度比例分配题数。"""
    if not ratio_dict:
        return {3: total}

    scale = max(ratio_dict.values())
    weights = {int(d): ratio / scale for d, ratio in ratio_dict.items()}
    weight_sum = sum(weights.values())
    quotas = {d: total * ratio / weight_sum for d, ratio in weights.items()}
    counts = {d: int(quota) for d, quota in quotas.items()}
    by_remainder = sorted(quotas, key=lambda d: (counts[d] - quotas[d], d))
    for d in by_remainder[:total - sum(counts.values())]:
        counts[d] += 1
    return {d: count for d, count in counts.items() if count}
