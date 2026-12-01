"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { api, http } from "@/lib/api";
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  Input,
  Label,
  Progress,
  Select,
  Textarea,
  useToast,
} from "@/components/ui";
import { MathText } from "@/components/MathText";
import {
  DIFFICULTY_LABEL,
  QUESTION_TYPE_LABEL,
  type KnowledgePoint,
  type LlmTaskStatus,
  type QuestionAnswer,
  type QuestionDetail,
  type QuestionMatchRule,
  type QuestionMediaItem,
  type QuestionType,
  type SubQuestion,
} from "@/lib/types";

interface Props {
  initial?: QuestionDetail | null;
}

interface KpPick {
  id: number;
  name: string;
  code?: string | null;
  path: string;
}

/** 把知识点树拍平成带路径的列表 */
function flattenKps(nodes: KnowledgePoint[], prefix = "", out: KpPick[] = []): KpPick[] {
  for (const n of nodes) {
    const path = prefix ? `${prefix} / ${n.name}` : n.name;
    out.push({ id: n.id, name: n.name.trim(), code: n.code, path });
    if (n.children?.length) flattenKps(n.children, path, out);
  }
  return out;
}

type KnowledgeLink = NonNullable<QuestionDetail["knowledge_points"]>[number];

interface TagSuggestions {
  question_type?: QuestionType;
  difficulty?: number;
  tags: string[];
  knowledge_points: string[];
}

interface SuggestionSelection {
  question_type?: QuestionType;
  difficulty?: number;
  tags?: string[];
  knowledge_point_ids?: number[];
}

function appendTags(current: string[], additions: string[]): string[] {
  const seen = new Set(current.map((tag) => tag.trim()));
  const fresh = additions.filter((tag) => {
    if (seen.has(tag)) return false;
    seen.add(tag);
    return true;
  });
  return fresh.length ? [...current, ...fresh] : current;
}

function parseSuggestions(result: unknown): TagSuggestions {
  if (!result || typeof result !== "object") throw new Error("未收到有效的 AI 打标建议");
  const { question_type, difficulty, tags, knowledge_points, error } = result as Record<string, unknown>;
  if (typeof error === "string" && error) throw new Error(error);
  const names = (value: unknown) => {
    const seen = new Set<string>();
    if (Array.isArray(value)) {
      for (const item of value) {
        if (typeof item !== "string") continue;
        const name = item.trim();
        if (name) seen.add(name);
      }
    }
    return [...seen];
  };
  const type = typeof question_type === "string" && Object.hasOwn(QUESTION_TYPE_LABEL, question_type)
    ? question_type as QuestionType
    : undefined;
  const level = typeof difficulty === "number" && Object.hasOwn(DIFFICULTY_LABEL, difficulty)
    ? difficulty
    : undefined;
  return { question_type: type, difficulty: level, tags: names(tags), knowledge_points: names(knowledge_points) };
}

const NEW_KNOWLEDGE_LINK = { is_primary: false, weight: 1 } as const;

function knowledgeLabel(kp: KpPick): string {
  return `${kp.path}（${kp.code || `#${kp.id}`}）`;
}

function KnowledgeSuggestion({
  name, points, linked, value, onChange,
}: {
  name: string;
  points: KpPick[];
  linked: number[];
  value?: number;
  onChange: (id: number | undefined) => void;
}) {
  const [search, setSearch] = React.useState("");
  const matches = points.filter((kp) => kp.name === name);
  if (matches.length === 1) {
    const kp = matches[0];
    const alreadyLinked = linked.includes(kp.id);
    return (
      <label className="flex items-start gap-2">
        <input type="checkbox" checked={value === kp.id} disabled={alreadyLinked}
          onChange={(e) => onChange(e.target.checked ? kp.id : undefined)} />
        <span>{knowledgeLabel(kp)}{alreadyLinked && " · 已关联"}</span>
      </label>
    );
  }

  const query = search.trim().toLowerCase();
  const candidates = query
    ? points.filter((kp) => knowledgeLabel(kp).toLowerCase().includes(query))
    : matches.length ? matches : points;
  // Keep the selection visible while changing the search text.
  const chosen = value === undefined ? undefined : points.find((kp) => kp.id === value);
  const choices = chosen && !candidates.includes(chosen) ? [chosen, ...candidates] : candidates;
  return (
    <div className="space-y-1 rounded-md border border-border p-2">
      <p><strong>{name}</strong> · {matches.length ? "有同名知识点" : "未精确匹配"}，请人工选择或跳过</p>
      <Input aria-label={`搜索「${name}」对应知识点`} placeholder="按名称、路径或编码搜索"
        value={search} onChange={(e) => setSearch(e.target.value)} disabled={points.length === 0} />
      <Select aria-label={`为「${name}」选择正式知识点`} value={value ?? ""}
        onChange={(e) => onChange(e.target.value ? Number(e.target.value) : undefined)}
        disabled={points.length === 0}>
        <option value="">{choices.length ? "不关联" : "未找到可选知识点"}</option>
        {choices.map((kp) => (
          <option key={kp.id} value={kp.id} disabled={linked.includes(kp.id)}>
            {knowledgeLabel(kp)}{linked.includes(kp.id) ? " · 已关联" : ""}
          </option>
        ))}
      </Select>
    </div>
  );
}

const RULE_TYPE_LABEL: Record<string, string> = {
  exact: "精确匹配 (文本去除空格后完全一致)",
  allow_set: "候选集合 (命中任一备选答案即算对)",
  numeric: "数值误差 (允许指定绝对误差)",
  fraction: "分数与小数等价 (如 1/2 == 0.5)",
  regex: "正则表达式 (符合自定义模式)",
  unordered_set: "无序解集 (如 x=1, x=2 与顺序无关)",
};

export function QuestionEditor({ initial }: Props) {
  const router = useRouter();
  const { show, node } = useToast();

  const isEdit = Boolean(initial?.id);

  // 基础题面
  const [stem, setStem] = React.useState(initial?.stem ?? "");
  const [qtype, setQtype] = React.useState<QuestionType>(initial?.question_type ?? "choice_single");
  const [difficulty, setDifficulty] = React.useState(initial?.difficulty ?? 3);
  const [totalScore, setTotalScore] = React.useState(initial?.total_score ?? 10);
  const [options, setOptions] = React.useState<string[]>(
    initial?.options?.length ? initial.options : ["", "", "", ""],
  );
  const [answer, setAnswer] = React.useState(initial?.answer ?? "");
  const [analysis, setAnalysis] = React.useState(initial?.analysis ?? "");
  const [tags, setTags] = React.useState(initial?.tags ?? []);
  const [tagInput, setTagInput] = React.useState("");
  const pendingTags = tagInput.split(/[,，]/).map((tag) => tag.trim()).filter(Boolean);
  const [isVerified, setIsVerified] = React.useState(initial?.is_verified ?? false);

  // 小问（复合题）
  const [subs, setSubs] = React.useState<SubQuestion[]>(
    initial?.sub_questions?.length
      ? initial.sub_questions.map((s) => ({
          id: s.id,
          label: s.label,
          stem: s.stem ?? "",
          score: s.score,
          answer: s.answer ?? "",
          analysis: s.analysis ?? "",
          display_order: s.display_order ?? 0,
        }))
      : [],
  );

  // 多空答案与等价匹配规则
  const [answers, setAnswers] = React.useState<QuestionAnswer[]>(
    initial?.answers?.length
      ? initial.answers.map((a) => ({
          id: a.id,
          blank_index: a.blank_index,
          answer_text: a.answer_text,
          is_primary: a.is_primary,
          match_rule: a.match_rule ?? { rule_type: "exact" },
        }))
      : [],
  );

  // 媒体关联
  const [mediaItems, setMediaItems] = React.useState<QuestionMediaItem[]>(
    initial?.media_items?.length
      ? initial.media_items.map((m) => ({
          id: m.id,
          media_id: m.media_id,
          usage_type: m.usage_type,
          display_order: m.display_order ?? 0,
          alt_text: m.alt_text ?? "",
          caption: m.caption ?? "",
          access_url: m.access_url,
          original_name: m.original_name,
        }))
      : [],
  );
  const [uploadingMedia, setUploadingMedia] = React.useState(false);

  // 知识点
  const [kpList, setKpList] = React.useState<KpPick[]>([]);
  const [kpKeyword, setKpKeyword] = React.useState("");
  const [selectedKps, setSelectedKps] = React.useState<KnowledgeLink[]>(initial?.knowledge_points ?? []);
  const primaryKp = selectedKps.find((kp) => kp.is_primary)?.kp_id;

  const [saved, setSaved] = React.useState({
    qtype,
    difficulty,
    tags,
    knowledgeIds: selectedKps.map((kp) => kp.kp_id),
  });

  const [saving, setSaving] = React.useState(false);
  const [task, setTask] = React.useState<LlmTaskStatus | null>(null);
  const [checking, setChecking] = React.useState(false);
  const [tagError, setTagError] = React.useState("");
  const tagOperation = React.useRef<AbortController | null>(null);
  const [suggestions, setSuggestions] = React.useState<TagSuggestions | null>(null);
  const [selection, setSelection] = React.useState<SuggestionSelection>({});
  const [pointSelection, setPointSelection] = React.useState(() => new Map<string, number>());
  const [applying, setApplying] = React.useState(false);
  const [applyError, setApplyError] = React.useState("");

  React.useEffect(() => () => tagOperation.current?.abort(), []);

  // 加载知识点树
  React.useEffect(() => {
    http
      .get<KnowledgePoint[]>("/api/v1/knowledge/tree")
      .then((tree) => setKpList(flattenKps(tree)))
      .catch(() => show("知识点加载失败，请确认已导入知识点", "error"));
  }, [show]);

  const filteredKps = React.useMemo(() => {
    const kw = kpKeyword.trim();
    return kw ? kpList.filter((k) => k.path.includes(kw)) : kpList;
  }, [kpList, kpKeyword]);

  const needOptions = qtype === "choice_single" || qtype === "choice_multi";

  async function onAutoTag() {
    if (!initial?.id || tagOperation.current) return;
    if (!stem.trim()) {
      setTagError("请先填写题干");
      return;
    }
    const operation = new AbortController();
    tagOperation.current = operation;
    setChecking(true);
    setTagError("");
    setApplyError("");
    setSuggestions(null);
    setSelection({});
    setPointSelection(new Map());
    try {
      const { task_id } = await http.post<{ task_id: number }>("/api/v1/llm/tag", {
        stem,
        options: needOptions ? options.filter((option) => option.trim()) : null,
        answer,
        question_id: initial.id,
      });
      const deadline = Date.now() + 7 * 60_000;
      while (!operation.signal.aborted && Date.now() < deadline) {
        const status = await api<LlmTaskStatus>(`/api/v1/llm/tasks/${task_id}`, { signal: operation.signal });
        if (operation.signal.aborted) return;
        setTask(status);
        if (status.status === "failed" || status.status === "cancelled") {
          throw new Error(status.error_message || (status.status === "cancelled" ? "打标任务已取消" : "打标失败"));
        }
        if (status.status === "success" || status.status === "partial_success") {
          const result = parseSuggestions(status.result);
          if (result.question_type === undefined && result.difficulty === undefined &&
              !result.tags.length && !result.knowledge_points.length) {
            show("AI 未返回可确认的打标建议", "info");
          } else {
            setSuggestions(result);
          }
          return;
        }
        const { promise, resolve } = Promise.withResolvers<void>();
        setTimeout(resolve, 1200);
        await promise;
      }
      if (!operation.signal.aborted) throw new Error("等待打标任务超时");
    } catch (e) {
      if (!operation.signal.aborted) setTagError(e instanceof Error ? e.message : "打标失败");
    } finally {
      tagOperation.current = null;
      if (!operation.signal.aborted) {
        setTask(null);
        setChecking(false);
      }
    }
  }

  const selectedPointIds = [...new Set(pointSelection.values())];
  const hasSelection = selection.question_type !== undefined || selection.difficulty !== undefined ||
    Boolean(selection.tags?.length || selectedPointIds.length);
  const keepTypeDraft = selection.question_type !== undefined && qtype !== saved.qtype && qtype !== selection.question_type;
  const keepDifficultyDraft = selection.difficulty !== undefined &&
    difficulty !== saved.difficulty && difficulty !== selection.difficulty;

  async function applySuggestions() {
    if (!initial?.id || !hasSelection) return;
    setApplying(true);
    setApplyError("");
    try {
      const payload = { ...selection };
      if (!payload.tags?.length) delete payload.tags;
      if (selectedPointIds.length) payload.knowledge_point_ids = selectedPointIds;
      await http.post(`/api/v1/questions/${initial.id}/apply-suggestions`, payload);

      const suggestedType = payload.question_type;
      const suggestedDifficulty = payload.difficulty;
      if (suggestedType !== undefined && !keepTypeDraft) setQtype(suggestedType);
      if (suggestedDifficulty !== undefined && !keepDifficultyDraft) setDifficulty(suggestedDifficulty);
      if (payload.tags) {
        const additions = payload.tags;
        setTags((current) => appendTags(current, additions));
      }
      if (selectedPointIds.length) {
        setSelectedKps((current) => {
          const ids = new Set(current.map((kp) => kp.kp_id));
          const additions = selectedPointIds.filter((id) => !ids.has(id));
          return additions.length ? [...current, ...additions.map((kp_id) => ({ kp_id, ...NEW_KNOWLEDGE_LINK }))] : current;
        });
      }
      setSaved((current) => ({
        qtype: suggestedType ?? current.qtype,
        difficulty: suggestedDifficulty ?? current.difficulty,
        tags: payload.tags ? appendTags(current.tags, payload.tags) : current.tags,
        knowledgeIds: [...new Set([...current.knowledgeIds, ...selectedPointIds])],
      }));
      setSelection({});
      setPointSelection(new Map());
      show(keepTypeDraft || keepDifficultyDraft
        ? "已保存 AI 建议；保留了手工草稿，普通保存会使用表单值。"
        : "已保存勾选的 AI 建议，其他草稿未提交。", "success");
    } catch (e) {
      setApplyError(e instanceof Error ? e.message : "应用打标建议失败");
    } finally {
      setApplying(false);
    }
  }

  // 媒体上传
  async function onUploadMediaFile(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadingMedia(true);
    try {
      const res = await http.upload<{ id: number; url: string; uuid: string }>("/api/v1/media/upload", file);
      const cleanName = file.name.replace(/\.[^/.]+$/, "");
      setMediaItems((prev) => [
        ...prev,
        {
          media_id: res.id,
          usage_type: "stem",
          display_order: prev.length,
          caption: cleanName,
          alt_text: cleanName,
          access_url: res.url,
          original_name: file.name,
        },
      ]);
      show("图片上传成功", "success");
    } catch (err) {
      show(err instanceof Error ? err.message : "图片上传失败", "error");
    } finally {
      setUploadingMedia(false);
      e.target.value = "";
    }
  }

  // 单事务聚合保存
  async function save(goList: boolean) {
    if (!stem.trim()) return show("题干不能为空", "error");
    setSaving(true);
    try {
      const payload = {
        stem,
        question_type: qtype,
        difficulty,
        total_score: Number(totalScore),
        options: needOptions ? options.filter((o) => o.trim()) : null,
        answer,
        analysis,
        tags: appendTags(tags, pendingTags),
        is_verified: isVerified,
        sub_questions: subs.map((s, idx) => ({
          label: s.label || `(${idx + 1})`,
          stem: s.stem ?? "",
          score: Number(s.score) || 0,
          answer: s.answer ?? "",
          analysis: s.analysis ?? "",
          display_order: idx,
        })),
        answers: answers.map((a, idx) => ({
          blank_index: Number(a.blank_index) || idx + 1,
          answer_text: a.answer_text,
          is_primary: a.is_primary,
          match_rule: a.match_rule,
        })),
        knowledge_points: selectedKps,
        media_items: mediaItems.map((m, idx) => ({
          media_id: m.media_id,
          usage_type: m.usage_type,
          display_order: idx,
          caption: m.caption,
          alt_text: m.alt_text,
        })),
      };

      let qid = initial?.id;
      if (isEdit && qid) {
        await http.patch(`/api/v1/questions/${qid}`, payload);
      } else {
        const r = await http.post<{ id: number }>("/api/v1/questions/", payload);
        qid = r.id;
      }
      setTags(payload.tags);
      setTagInput("");
      setSaved({ qtype, difficulty, tags: payload.tags, knowledgeIds: selectedKps.map((kp) => kp.kp_id) });
      setSelection({});
      setPointSelection(new Map());

      show("单事务聚合保存成功", "success");
      if (goList) router.push("/questions");
      else if (!isEdit) router.push(`/questions/${qid}/edit`);
    } catch (e) {
      show(e instanceof Error ? e.message : "保存失败", "error");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="grid gap-6 lg:grid-cols-[1fr_360px]">
      {/* 左侧：题面、小问、多空规则、媒体 */}
      <div className="space-y-4">
        {/* 基础题面 */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div className="flex items-center gap-3">
              <CardTitle>{isEdit ? `编辑题目 #${initial?.id}` : "新建题目"}</CardTitle>
              <Badge tone={isVerified ? "success" : "warning"}>
                {isVerified ? "已校对" : "待校对"}
              </Badge>
            </div>
            <div className="flex items-center gap-2">
              <label className="flex cursor-pointer items-center gap-1.5 text-xs text-muted-foreground hover:text-foreground">
                <input
                  type="checkbox"
                  className="h-4 w-4 rounded"
                  checked={isVerified}
                  onChange={(e) => setIsVerified(e.target.checked)}
                />
                标记为已校对
              </label>
              {isEdit ? (
                <Button variant="outline" size="sm" onClick={onAutoTag} disabled={checking || applying || saving}>
                  {checking ? "正在生成 AI 建议…" : "获取 AI 打标建议"}
                </Button>
              ) : (
                <span className="text-xs text-muted-foreground">保存题目后可获取 AI 打标建议</span>
              )}
            </div>
          </CardHeader>
          {checking && (
            <CardContent className="space-y-1 text-sm" role="status">
              <p>{task?.progress_message || "正在等待 AI 分析…"}</p>
              {task && <Progress value={task.progress} />}
            </CardContent>
          )}
          {tagError && (
            <CardContent role="alert" className="text-sm text-red-700">{tagError}</CardContent>
          )}
          {suggestions && (
            <CardContent className="space-y-3">
              <fieldset aria-label="AI 打标建议" className="space-y-3 rounded-md border border-border p-3 text-sm"
                disabled={applying || saving}>
                <legend className="px-1 font-medium">确认 AI 打标建议</legend>
                <p className="text-muted-foreground">仅保存你勾选或选择的建议，不会提交其他表单草稿。标签与知识点只追加，不会移除已有项。</p>
                {suggestions.question_type !== undefined && (
                  <label className="flex items-center gap-2">
                    <input type="checkbox" checked={selection.question_type !== undefined}
                      disabled={saved.qtype === suggestions.question_type}
                      onChange={(e) => setSelection({ ...selection, question_type: e.target.checked ? suggestions.question_type : undefined })} />
                    题型：{QUESTION_TYPE_LABEL[suggestions.question_type]}（已保存：{QUESTION_TYPE_LABEL[saved.qtype]}）
                  </label>
                )}
                {suggestions.difficulty !== undefined && (
                  <label className="flex items-center gap-2">
                    <input type="checkbox" checked={selection.difficulty !== undefined}
                      disabled={saved.difficulty === suggestions.difficulty}
                      onChange={(e) => setSelection({ ...selection, difficulty: e.target.checked ? suggestions.difficulty : undefined })} />
                    难度：{DIFFICULTY_LABEL[suggestions.difficulty]}（已保存：{DIFFICULTY_LABEL[saved.difficulty]}）
                  </label>
                )}
                {suggestions.tags.length > 0 && (
                  <div className="space-y-1">
                    <p className="font-medium">标签建议</p>
                    {suggestions.tags.map((tag) => {
                      const exists = saved.tags.some((savedTag) => savedTag.trim() === tag);
                      return (
                        <label key={tag} className="flex items-center gap-2">
                          <input type="checkbox" checked={selection.tags?.includes(tag) ?? false} disabled={exists}
                            onChange={(e) => setSelection({
                              ...selection,
                              tags: e.target.checked ? [...(selection.tags ?? []), tag] : selection.tags?.filter((item) => item !== tag),
                            })} />
                          {tag}{exists && " · 已有标签"}
                        </label>
                      );
                    })}
                  </div>
                )}
                {suggestions.knowledge_points.length > 0 && (
                  <div className="space-y-2">
                    <p className="font-medium">知识点建议</p>
                    {suggestions.knowledge_points.map((name) => (
                      <KnowledgeSuggestion key={name} name={name} points={kpList} linked={saved.knowledgeIds}
                        value={pointSelection.get(name)}
                        onChange={(id) => setPointSelection((current) => {
                          const next = new Map(current);
                          if (id === undefined) next.delete(name);
                          else next.set(name, id);
                          return next;
                        })} />
                    ))}
                  </div>
                )}
                {(keepTypeDraft || keepDifficultyDraft) && (
                  <p className="text-muted-foreground">已选的题型或难度有手工草稿。应用后草稿仍保留，普通保存会使用表单值。</p>
                )}
                {applyError && <p role="alert" className="text-red-700">{applyError}</p>}
                <div className="flex flex-wrap gap-2">
                  <Button size="sm" onClick={applySuggestions} disabled={!hasSelection}>
                    {applying ? "正在应用建议…" : "应用已选建议"}
                  </Button>
                  <Button variant="ghost" size="sm" onClick={() => setSuggestions(null)}>关闭建议</Button>
                </div>
              </fieldset>
            </CardContent>
          )}
          <CardContent className="space-y-4">
            <div>
              <Label>题干（支持 LaTeX：$x^2$ 行内，$$...$$ 独立成行）</Label>
              <Textarea
                value={stem}
                onChange={(e) => setStem(e.target.value)}
                placeholder="例如：已知 $x^2 - 5x + 6 = 0$，求 $x$ 的值。"
              />
            </div>

            <div className="rounded-md border border-border bg-muted/40 p-3">
              <div className="mb-1 text-xs text-muted-foreground">实时预览</div>
              <MathText className="text-sm leading-relaxed">{stem}</MathText>
            </div>

            <div className="grid grid-cols-2 gap-4 md:grid-cols-4">
              <div>
                <Label htmlFor="editor-question-type">题型</Label>
                <Select id="editor-question-type" value={qtype} disabled={applying}
                  onChange={(e) => setQtype(e.target.value as QuestionType)}>
                  {Object.entries(QUESTION_TYPE_LABEL).map(([v, l]) => (
                    <option key={v} value={v}>
                      {l}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label htmlFor="editor-difficulty">难度</Label>
                <Select id="editor-difficulty" value={difficulty} disabled={applying}
                  onChange={(e) => setDifficulty(Number(e.target.value))}>
                  {[1, 2, 3, 4, 5].map((d) => (
                    <option key={d} value={d}>
                      {DIFFICULTY_LABEL[d]}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label>总分</Label>
                <Input
                  type="number"
                  step="0.5"
                  value={totalScore}
                  onChange={(e) => setTotalScore(Number(e.target.value))}
                />
              </div>
              <div className="col-span-2 md:col-span-4">
                <Label htmlFor="editor-tags">标签（逗号分隔）</Label>
                {tags.length > 0 && (
                  <div className="my-1 flex flex-wrap gap-1">
                    {tags.map((tag, index) => (
                      <Badge key={index}>
                        {tag}
                        <button type="button" className="ml-1 px-1" aria-label={`移除标签 ${tag}`} disabled={applying || saving}
                          onClick={() => setTags((current) => current.filter((_, i) => i !== index))}>×</button>
                      </Badge>
                    ))}
                  </div>
                )}
                <div className="flex gap-2">
                  <Input id="editor-tags" value={tagInput} disabled={saving} onChange={(e) => setTagInput(e.target.value)}
                    placeholder="期中,易错"
                    onKeyDown={(e) => {
                      if (e.key !== "Enter" || e.nativeEvent.isComposing || applying || !pendingTags.length) return;
                      e.preventDefault();
                      setTags((current) => appendTags(current, pendingTags));
                      setTagInput("");
                    }} />
                  <Button variant="outline" disabled={applying || saving || !pendingTags.length} onClick={() => {
                    setTags((current) => appendTags(current, pendingTags));
                    setTagInput("");
                  }}>添加标签</Button>
                </div>
              </div>
            </div>

            {needOptions && (
              <div>
                <Label>选项</Label>
                <div className="space-y-2">
                  {options.map((o, i) => (
                    <div key={i} className="flex gap-2">
                      <span className="w-8 pt-2 text-sm text-muted-foreground">
                        {String.fromCharCode(65 + i)}.
                      </span>
                      <Input
                        value={o}
                        onChange={(e) => {
                          const next = [...options];
                          next[i] = e.target.value;
                          setOptions(next);
                        }}
                        placeholder={`选项 ${String.fromCharCode(65 + i)}`}
                      />
                      <Button
                        variant="ghost"
                        size="sm"
                        onClick={() => setOptions(options.filter((_, idx) => idx !== i))}
                      >
                        删
                      </Button>
                    </div>
                  ))}
                </div>
                <Button
                  variant="outline"
                  size="sm"
                  className="mt-2"
                  onClick={() => setOptions([...options, ""])}
                >
                  + 加选项
                </Button>
              </div>
            )}

            <div>
              <Label>主答案（主观题或选择题答案）</Label>
              <Textarea value={answer} onChange={(e) => setAnswer(e.target.value)} placeholder="如：$x=2$ 或 $x=3$" />
            </div>

            <div>
              <Label>解析</Label>
              <Textarea value={analysis} onChange={(e) => setAnalysis(e.target.value)} />
            </div>
          </CardContent>
        </Card>

        {/* 多空答案与等价规则 */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>多空独立答案与等价规则</CardTitle>
              <p className="text-xs text-muted-foreground">
                支持填空题多空独立打分、集合备选答案、数值误差、分数小数等价与正则匹配
              </p>
            </div>
            <Button
              variant="outline"
              size="sm"
              onClick={() =>
                setAnswers([
                  ...answers,
                  {
                    blank_index: answers.length + 1,
                    answer_text: "",
                    is_primary: true,
                    match_rule: { rule_type: "exact" },
                  },
                ])
              }
            >
              + 加一个空
            </Button>
          </CardHeader>
          <CardContent className="space-y-3">
            {answers.length === 0 ? (
              <p className="text-sm text-muted-foreground">暂未配置多空答案，单空题可直接使用上方主答案。</p>
            ) : (
              answers.map((a, i) => {
                const currentRule = a.match_rule || {};
                const ruleType = currentRule.rule_type || "exact";
                return (
                  <div key={i} className="space-y-2 rounded-md border border-border bg-card/60 p-3 text-sm">
                    <div className="grid gap-2 md:grid-cols-[100px_1fr_160px_auto]">
                      <div>
                        <Label>空号</Label>
                        <Input
                          type="number"
                          min={1}
                          value={a.blank_index}
                          onChange={(e) => {
                            const n = [...answers];
                            n[i] = { ...a, blank_index: Number(e.target.value) || 1 };
                            setAnswers(n);
                          }}
                        />
                      </div>
                      <div>
                        <Label>标准答案文本</Label>
                        <Input
                          placeholder="例如: 1/2 或 0.5"
                          value={a.answer_text}
                          onChange={(e) => {
                            const n = [...answers];
                            n[i] = { ...a, answer_text: e.target.value };
                            setAnswers(n);
                          }}
                        />
                      </div>
                      <div>
                        <Label>等价匹配规则</Label>
                        <Select
                          value={ruleType}
                          onChange={(e) => {
                            const n = [...answers];
                            const newType = e.target.value as QuestionMatchRule["rule_type"];
                            n[i] = {
                              ...a,
                              match_rule: { ...currentRule, rule_type: newType },
                            };
                            setAnswers(n);
                          }}
                        >
                          {Object.entries(RULE_TYPE_LABEL).map(([v, l]) => (
                            <option key={v} value={v}>
                              {l}
                            </option>
                          ))}
                        </Select>
                      </div>
                      <div className="flex items-end">
                        <Button
                          variant="ghost"
                          size="sm"
                          onClick={() => setAnswers(answers.filter((_, idx) => idx !== i))}
                        >
                          删
                        </Button>
                      </div>
                    </div>

                    {/* 规则特定参数 */}
                    {ruleType === "allow_set" && (
                      <div className="rounded bg-muted/40 p-2 text-xs">
                        <Label>允许的备选答案列表（逗号分隔）</Label>
                        <Input
                          placeholder="例如: 0.5, 1/2, 50%"
                          value={(currentRule.allow_set || []).join(", ")}
                          onChange={(e) => {
                            const n = [...answers];
                            const list = e.target.value.split(/[,，]/).map((s) => s.trim()).filter(Boolean);
                            n[i] = {
                              ...a,
                              match_rule: { ...currentRule, allow_set: list },
                            };
                            setAnswers(n);
                          }}
                        />
                      </div>
                    )}

                    {ruleType === "numeric" && (
                      <div className="grid grid-cols-2 gap-2 rounded bg-muted/40 p-2 text-xs">
                        <div>
                          <Label>绝对允许容差（tolerance）</Label>
                          <Input
                            type="number"
                            step="0.001"
                            placeholder="默认: 0.0001"
                            value={currentRule.tolerance ?? 0.0001}
                            onChange={(e) => {
                              const n = [...answers];
                              n[i] = {
                                ...a,
                                match_rule: { ...currentRule, tolerance: Number(e.target.value) },
                              };
                              setAnswers(n);
                            }}
                          />
                        </div>
                      </div>
                    )}

                    {ruleType === "regex" && (
                      <div className="rounded bg-muted/40 p-2 text-xs">
                        <Label>正则表达式匹配模式</Label>
                        <Input
                          placeholder="例如: ^[xX]\\s*=\\s*\\d+$"
                          value={currentRule.pattern || ""}
                          onChange={(e) => {
                            const n = [...answers];
                            n[i] = {
                              ...a,
                              match_rule: { ...currentRule, pattern: e.target.value },
                            };
                            setAnswers(n);
                          }}
                        />
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </CardContent>
        </Card>

        {/* 小问 */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <CardTitle>小问（复合题可拆，用于独立给分与学情聚合）</CardTitle>
            <Button
              variant="outline"
              size="sm"
              onClick={() =>
                setSubs([
                  ...subs,
                  { label: `(${subs.length + 1})`, stem: "", score: 0, answer: "", analysis: "" },
                ])
              }
            >
              + 加小问
            </Button>
          </CardHeader>
          <CardContent className="space-y-3">
            {subs.length === 0 ? (
              <p className="text-sm text-muted-foreground">无小问。单道题可留空。</p>
            ) : (
              subs.map((s, i) => (
                <div
                  key={i}
                  className="grid gap-2 rounded-md border border-border p-3 md:grid-cols-[80px_1fr_90px_1fr_auto]"
                >
                  <Input
                    value={s.label}
                    onChange={(e) => {
                      const n = [...subs];
                      n[i] = { ...s, label: e.target.value };
                      setSubs(n);
                    }}
                  />
                  <Input
                    placeholder="小问题干"
                    value={s.stem ?? ""}
                    onChange={(e) => {
                      const n = [...subs];
                      n[i] = { ...s, stem: e.target.value };
                      setSubs(n);
                    }}
                  />
                  <Input
                    type="number"
                    step="0.5"
                    placeholder="分值"
                    value={s.score}
                    onChange={(e) => {
                      const n = [...subs];
                      n[i] = { ...s, score: Number(e.target.value) };
                      setSubs(n);
                    }}
                  />
                  <Input
                    placeholder="小问答案"
                    value={s.answer ?? ""}
                    onChange={(e) => {
                      const n = [...subs];
                      n[i] = { ...s, answer: e.target.value };
                      setSubs(n);
                    }}
                  />
                  <Button
                    variant="ghost"
                    size="sm"
                    onClick={() => setSubs(subs.filter((_, idx) => idx !== i))}
                  >
                    删
                  </Button>
                </div>
              ))
            )}
          </CardContent>
        </Card>

        {/* 媒体配图 */}
        <Card>
          <CardHeader className="flex flex-row items-center justify-between">
            <div>
              <CardTitle>题目配图与媒体附件</CardTitle>
              <p className="text-xs text-muted-foreground">
                支持 PNG / JPG / SVG 格式，上传后自动排重；可一键将图片代码插入题干或解析
              </p>
            </div>
            <label className="cursor-pointer">
              <span className="inline-flex items-center justify-center rounded-md border border-input bg-background px-3 py-1.5 text-xs font-medium hover:bg-accent hover:text-accent-foreground">
                {uploadingMedia ? "上传中..." : "+ 上传图片"}
              </span>
              <input
                type="file"
                className="hidden"
                accept="image/png,image/jpeg,image/webp,image/svg+xml"
                disabled={uploadingMedia}
                onChange={onUploadMediaFile}
              />
            </label>
          </CardHeader>
          <CardContent className="space-y-3">
            {mediaItems.length === 0 ? (
              <p className="text-sm text-muted-foreground">暂无关联配图。可点击上方按钮上传配图。</p>
            ) : (
              <div className="grid gap-3 sm:grid-cols-2">
                {mediaItems.map((m, i) => (
                  <div key={i} className="flex gap-3 rounded-md border border-border p-3">
                    {m.access_url && (
                      <div className="h-16 w-16 flex-shrink-0 overflow-hidden rounded bg-muted/30">
                        {/* eslint-disable-next-line @next/next/no-img-element */}
                        <img
                          src={m.access_url}
                          alt={m.caption || "配图"}
                          className="h-full w-full object-contain"
                        />
                      </div>
                    )}
                    <div className="flex-1 space-y-1.5 text-xs">
                      <div className="flex items-center justify-between">
                        <span className="font-medium truncate max-w-[120px]">{m.original_name || `图片 #${m.media_id}`}</span>
                        <Button
                          variant="ghost"
                          size="sm"
                          className="h-6 px-1.5 text-xs text-red-600"
                          onClick={() => setMediaItems(mediaItems.filter((_, idx) => idx !== i))}
                        >
                          移除
                        </Button>
                      </div>
                      <div className="grid grid-cols-2 gap-1.5">
                        <Select
                          value={m.usage_type}
                          onChange={(e) => {
                            const n = [...mediaItems];
                            n[i] = { ...m, usage_type: e.target.value as QuestionMediaItem["usage_type"] };
                            setMediaItems(n);
                          }}
                        >
                          <option value="stem">题干图</option>
                          <option value="option">选项图</option>
                          <option value="analysis">解析图</option>
                          <option value="attachment">附件</option>
                        </Select>
                        <Input
                          placeholder="说明/图号"
                          value={m.caption || ""}
                          onChange={(e) => {
                            const n = [...mediaItems];
                            n[i] = { ...m, caption: e.target.value };
                            setMediaItems(n);
                          }}
                        />
                      </div>
                      {m.access_url && (
                        <div className="flex gap-2 pt-1">
                          <button
                            type="button"
                            className="text-primary hover:underline text-[11px]"
                            onClick={() => {
                              const tag = `\n![${m.caption || "配图"}](${m.access_url})\n`;
                              setStem((prev) => prev + tag);
                              show("已将图片插入题干末尾", "info");
                            }}
                          >
                            插入题干
                          </button>
                          <button
                            type="button"
                            className="text-primary hover:underline text-[11px]"
                            onClick={() => {
                              const tag = `\n![${m.caption || "解析图"}](${m.access_url})\n`;
                              setAnalysis((prev) => prev + tag);
                              show("已将图片插入解析末尾", "info");
                            }}
                          >
                            插入解析
                          </button>
                        </div>
                      )}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>
      </div>

      {/* 右侧：知识点 + 保存 */}
      <div className="space-y-4">
        <Card>
          <CardHeader>
            <CardTitle>知识点关联</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <Input
              value={kpKeyword}
              onChange={(e) => setKpKeyword(e.target.value)}
              placeholder="搜索知识点"
            />
            <div className="max-h-80 space-y-1 overflow-y-auto rounded-md border border-border p-2">
              {filteredKps.length === 0 && (
                <p className="p-2 text-sm text-muted-foreground">未找到知识点，请先到「知识点」页导入</p>
              )}
              {filteredKps.map((k) => {
                const checked = selectedKps.some((kp) => kp.kp_id === k.id);
                return (
                  <div key={k.id} className="flex items-center gap-2 rounded px-1 py-1 hover:bg-accent/50">
                    <label className="flex flex-1 cursor-pointer items-center gap-2 text-sm">
                      <input
                        type="checkbox"
                        className="h-4 w-4 cursor-pointer"
                        checked={checked}
                        disabled={applying}
                        onChange={(e) => {
                          const add = e.target.checked;
                          setSelectedKps((current) => add ? [...current, { kp_id: k.id, ...NEW_KNOWLEDGE_LINK }]
                            : current.filter((kp) => kp.kp_id !== k.id));
                        }}
                      />
                      {k.path}
                    </label>
                    {checked && (
                      <button
                        className={
                          "rounded px-1.5 py-0.5 text-xs " +
                          (primaryKp === k.id ? "bg-blue-600 text-white" : "bg-muted")
                        }
                        onClick={() => setSelectedKps((current) => current.map((kp) => ({
                          ...kp, is_primary: kp.kp_id === k.id && !kp.is_primary,
                        })))}
                        disabled={applying}
                        title="设为主知识点"
                      >
                        主
                      </button>
                    )}
                  </div>
                );
              })}
            </div>
            <div className="text-xs text-muted-foreground">
              已选 {selectedKps.length} 个{primaryKp ? " · 已设主知识点" : " · 未设主知识点"}
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="space-y-2 pt-6">
            <Button className="w-full" onClick={() => save(false)} disabled={saving || applying}>
              {saving ? "单事务保存中..." : "保存"}
            </Button>
            <Button variant="outline" className="w-full" onClick={() => save(true)} disabled={saving || applying}>
              保存并返回列表
            </Button>
            <Button variant="ghost" className="w-full" onClick={() => router.push("/questions")}>
              取消
            </Button>
          </CardContent>
        </Card>
      </div>

      {node}
    </div>
  );
}
