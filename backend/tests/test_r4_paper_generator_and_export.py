"""R4 智能组卷与试卷导出端到端集成测试。"""

import io
from base64 import b64decode
from pathlib import Path
from urllib.parse import unquote

import docx
import pytest
from alembic.config import Config
from fastapi.testclient import TestClient
from PIL import Image
from sqlmodel import Session, create_engine, select, text

from alembic import command
from app.core.config import settings
from app.models.media import MediaResource, MediaUsageType, QuestionMedia
from app.models.paper import PaperQuestion, PaperQuestionMedia
from app.models.question import Question
from app.practice_v0011 import examples
from app.services.backup_service import create_backup, restore_from_backup
from app.services.paper_snapshot import capture_paper_snapshots


def _init_auth(client: TestClient) -> tuple[dict[str, str], dict[str, str]]:
    """初始化管理员与测试教师。"""
    res = client.post(
        "/api/v1/auth/register",
        json={"username": "admin", "password": "password123", "real_name": "系统管理员"},
    )
    assert res.status_code == 200
    admin_token = res.json()["access_token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}

    res = client.post(
        "/api/v1/users/",
        headers=admin_headers,
        json={"username": "teacher1", "password": "password123", "real_name": "数学张老师", "role": "teacher"},
    )
    assert res.status_code == 201

    login_res = client.post("/api/v1/auth/login", data={"username": "teacher1", "password": "password123"})
    assert login_res.status_code == 200
    teacher_token = login_res.json()["access_token"]
    teacher_headers = {"Authorization": f"Bearer {teacher_token}"}

    return admin_headers, teacher_headers


def _seed_bank(client: TestClient, teacher_headers: dict[str, str]) -> dict[str, list[int]]:
    """通过 API 快速建立测试题库。"""
    # 建立知识点
    kp1 = client.post("/api/v1/knowledge/", headers=teacher_headers, json={"code": "K-01", "name": "代数", "grade": 7}).json()["id"]
    kp2 = client.post("/api/v1/knowledge/", headers=teacher_headers, json={"code": "K-02", "name": "几何", "grade": 7}).json()["id"]

    q_ids: dict[str, list[int]] = {"choice_single": [], "fill": [], "solution": []}

    # 5 道单选
    for i in range(5):
        r = client.post(
            "/api/v1/questions/",
            headers=teacher_headers,
            json={
                "stem": f"单选题 #{i + 1}：已知 $x+{i}=10$，求 $x$。",
                "options": ["A. 1", "B. 2", "C. 3", "D. 4"],
                "question_type": "choice_single",
                "difficulty": (i % 3) + 1,
                "total_score": 3.0,
                "answer": "A",
                "analysis": f"解一元一次方程，将常数项移到右侧得 $x=10-{i}$。",
                "knowledge_points": [{"kp_id": kp1 if i < 3 else kp2, "is_primary": True}],
            },
        )
        assert r.status_code == 201
        q_ids["choice_single"].append(r.json()["id"])

    # 4 道填空
    for i in range(4):
        r = client.post(
            "/api/v1/questions/",
            headers=teacher_headers,
            json={
                "stem": f"填空题 #{i + 1}：计算 $2^{i + 1}$ 的值。",
                "question_type": "fill",
                "difficulty": (i % 3) + 2,
                "total_score": 4.0,
                "answer": str(2 ** (i + 1)),
                "analysis": "根据幂运算规则展开计算即可。",
                "knowledge_points": [{"kp_id": kp1, "is_primary": True}],
            },
        )
        assert r.status_code == 201
        q_ids["fill"].append(r.json()["id"])

    # 3 道解答
    for i in range(3):
        r = client.post(
            "/api/v1/questions/",
            headers=teacher_headers,
            json={
                "stem": f"解答题 #{i + 1}：已知三角形三边长，求面积。",
                "question_type": "solution",
                "difficulty": i + 3,
                "total_score": 10.0,
                "answer": "根据海伦公式计算面积。",
                "analysis": "半周长 $p=(a+b+c)/2$，代入面积公式即可求解。",
                "knowledge_points": [{"kp_id": kp2, "is_primary": True}],
            },
        )
        assert r.status_code == 201
        q_ids["solution"].append(r.json()["id"])

    return q_ids


def test_generate_paper_api_flow_and_structured_error(client: TestClient):
    """测试通过 API 触发智能组卷、硬约束不足报错及发布流程。"""
    _, teacher_h = _init_auth(client)
    _seed_bank(client, teacher_h)

    # 1. 约束不可满足：请求 20 道单选题（题库仅有 5 道）
    bad_req = {
        "title": "超量单选题试卷",
        "constraint": {
            "type_distribution": {"choice_single": 20, "fill": 2},
            "difficulty_ratio": {"1": 0.5, "2": 0.5},
            "total_score": 100,
        },
    }
    fail_res = client.post("/api/v1/papers/generate", headers=teacher_h, json=bad_req)
    assert fail_res.status_code == 422
    err_body = fail_res.json()["detail"]
    assert err_body["error"] == "constraint_unsatisfiable"
    assert "choice_single" in err_body["missing_types"]
    assert err_body["missing_types"]["choice_single"]["shortage"] == 15

    # 2. 正常组卷请求：单选 3 道，填空 2 道，解答 1 道，总分 50 分
    good_req = {
        "title": "七年级数学期中练习卷",
        "constraint": {
            "type_distribution": {"choice_single": 3, "fill": 2, "solution": 1},
            "difficulty_ratio": {"1": 0.3, "2": 0.4, "3": 0.3},
            "total_score": 50.0,
            "seed": 42,
        },
    }
    gen_res = client.post("/api/v1/papers/generate", headers=teacher_h, json=good_req)
    assert gen_res.status_code == 200
    gen_data = gen_res.json()
    paper_id = gen_data["paper_id"]
    assert gen_data["question_count"] == 6
    assert gen_data["total_score"] == 50.0

    # 3. 查看试卷详情状态为 draft
    paper_detail = client.get(f"/api/v1/papers/{paper_id}", headers=teacher_h).json()
    assert paper_detail["status"] == "draft"
    assert len(paper_detail["questions"]) == 6

    # 4. 发布试卷
    pub_res = client.post(f"/api/v1/papers/{paper_id}/publish", headers=teacher_h)
    assert pub_res.status_code == 200
    paper_pub = client.get(f"/api/v1/papers/{paper_id}", headers=teacher_h).json()
    assert paper_pub["status"] == "published"


@pytest.mark.parametrize("malformed", [
    {"type_distribution": {"choice_single": 1, "typo": 1}},
    {"difficulty_ratio": {"bad": 0.5, "3": 0.5}},
    {"difficulty_ratio": {"6": 1}},
    {"difficulty_ratio": {"3": 0}},
    {"type_scores": {"choice_single": -1}},
    {"type_scores": {"fill": 2}},
])
def test_generate_rejects_invalid_constraint_inputs(client: TestClient, malformed):
    _, teacher_h = _init_auth(client)
    created = client.post("/api/v1/questions/", headers=teacher_h, json={"stem": "候选单选题"})
    assert created.status_code == 201
    constraint = {"type_distribution": {"choice_single": 1}, **malformed}
    res = client.post("/api/v1/papers/generate", headers=teacher_h, json={"constraint": constraint})
    assert res.status_code == 422
    assert client.get("/api/v1/papers/", headers=teacher_h).json() == []


def test_paper_question_adjustment_endpoints(client: TestClient):
    """测试试卷题目的单题微调：改分自动重算总分、题目替换、题目删除及批量重排。"""
    _, teacher_h = _init_auth(client)
    _seed_bank(client, teacher_h)

    # 生成初始试卷
    gen_res = client.post(
        "/api/v1/papers/generate",
        headers=teacher_h,
        json={
            "title": "微调试卷",
            "constraint": {
                "type_distribution": {"choice_single": 2, "fill": 2},
                "total_score": 20.0,
            },
        },
    ).json()
    paper_id = gen_res["paper_id"]

    detail = client.get(f"/api/v1/papers/{paper_id}", headers=teacher_h).json()
    questions = detail["questions"]
    assert len(questions) == 4
    pq1 = questions[0]
    pq2 = questions[1]

    # 1. 修改单题分值：将第 1 题分值从 5 分改为 10 分
    update_res = client.put(
        f"/api/v1/papers/{paper_id}/questions/{pq1['id']}",
        headers=teacher_h,
        json={"score": 10.0},
    )
    assert update_res.status_code == 200
    assert update_res.json()["score"] == 10.0

    # 验证试卷总分从 20 分自动重算并更新为 25 分
    fresh_paper = client.get(f"/api/v1/papers/{paper_id}", headers=teacher_h).json()
    assert fresh_paper["total_score"] == 25.0

    # 2. 题目替换：替换第 2 题
    old_stem = pq2["stem"]
    replace_res = client.post(
        f"/api/v1/papers/{paper_id}/questions/{pq2['id']}/replace",
        headers=teacher_h,
        json={},
    )
    assert replace_res.status_code == 200
    replaced_pq = replace_res.json()
    assert replaced_pq["stem"] != old_stem

    # 3. 题目重排
    reorder_res = client.put(
        f"/api/v1/papers/{paper_id}/questions/reorder",
        headers=teacher_h,
        json={
            "items": [
                {"paper_question_id": pq1["id"], "display_order": 2},
                {"paper_question_id": pq2["id"], "display_order": 1},
            ]
        },
    )
    assert reorder_res.status_code == 200

    # 4. 删除单题：删除第 1 题
    del_res = client.delete(
        f"/api/v1/papers/{paper_id}/questions/{pq1['id']}",
        headers=teacher_h,
    )
    assert del_res.status_code == 200

    # 验证题目总数由 4 变 3，题号连续
    after_del = client.get(f"/api/v1/papers/{paper_id}", headers=teacher_h).json()
    assert len(after_del["questions"]) == 3
    orders = [q["display_order"] for q in after_del["questions"]]
    assert orders == [1, 2, 3]

    # 两道填空题之间插入选择题时，导出仍应按新题号顺序。
    after = after_del["questions"]
    moving = after[0]
    res = client.put(
        f"/api/v1/papers/{paper_id}/questions/{moving['id']}",
        headers=teacher_h, json={"display_order": 2, "score": 0.25},
    )
    assert res.status_code == 200
    before = client.get(f"/api/v1/papers/{paper_id}", headers=teacher_h).json()
    assert before["total_score"] == 10.25
    assert [row["id"] for row in before["questions"]] == [after[1]["id"], moving["id"], after[2]["id"]]
    markdown = client.get(f"/api/v1/papers/{paper_id}/export?format=markdown", headers=teacher_h)
    word = client.get(f"/api/v1/papers/{paper_id}/export?format=word", headers=teacher_h)
    assert markdown.status_code == word.status_code == 200
    word_text = "\n".join(p.text for p in docx.Document(io.BytesIO(word.content)).paragraphs)
    for text_content in (markdown.text, word_text):
        assert text_content.index(after[1]["stem"]) < text_content.index(moving["stem"]) < text_content.index(after[2]["stem"])

    reorder = client.put(
        f"/api/v1/papers/{paper_id}/questions/reorder", headers=teacher_h,
        json={"items": [{"paper_question_id": moving["id"], "display_order": 1}]},
    )
    assert reorder.status_code == 422
    edit = client.put(
        f"/api/v1/papers/{paper_id}/questions/{moving['id']}", headers=teacher_h, json={"score": None},
    )
    assert edit.status_code == 422
    assert client.get(f"/api/v1/papers/{paper_id}", headers=teacher_h).json() == before


def test_replacement_keeps_generated_hard_constraints(client: TestClient):
    _, teacher_h = _init_auth(client)
    required, forbidden = [
        client.post(
            "/api/v1/knowledge/", headers=teacher_h,
            json={"code": code, "name": name, "grade": 7},
        ).json()["id"]
        for code, name in (("REQ", "必须"), ("NO", "禁止"))
    ]

    def add(stem, *, kind="choice_single", tags=()):
        response = client.post(
            "/api/v1/questions/", headers=teacher_h,
            json={"stem": stem, "question_type": kind, "knowledge_points": [{"kp_id": kp} for kp in tags]},
        )
        assert response.status_code == 201
        return response.json()["id"]

    source_id = add("保留必含知识点的原题", tags=(required,))
    generated = client.post(
        "/api/v1/papers/generate", headers=teacher_h,
        json={"constraint": {
            "type_distribution": {"choice_single": 1},
            "required_kps": [required], "forbidden_kps": [forbidden],
        }},
    )
    assert generated.status_code == 200
    data = generated.json()
    path = f"/api/v1/papers/{data['paper_id']}/questions/{data['questions'][0]['id']}/replace"
    for candidate in (
        source_id,
        add("缺少必含标签"),
        add("含禁止标签", tags=(required, forbidden)),
        add("不同题型", kind="fill", tags=(required,)),
    ):
        res = client.post(path, headers=teacher_h, json={"target_question_id": candidate})
        assert res.status_code == 422
    add("合规替补题", tags=(required,))
    replaced = client.post(path, headers=teacher_h, json={})
    assert replaced.status_code == 200
    assert replaced.json()["stem"] == "合规替补题"


def test_export_markdown_stream(client: TestClient):
    """测试真实 Markdown 导出文件流及排版内容。"""
    _, teacher_h = _init_auth(client)
    _seed_bank(client, teacher_h)

    gen_res = client.post(
        "/api/v1/papers/generate",
        headers=teacher_h,
        json={
            "title": "初一数学随堂达标卷",
            "constraint": {
                "type_distribution": {"choice_single": 2, "fill": 1},
                "total_score": 30.0,
            },
        },
    ).json()
    paper_id = gen_res["paper_id"]

    # 调用 Markdown 导出
    export_res = client.get(f"/api/v1/papers/{paper_id}/export?format=markdown", headers=teacher_h)
    assert export_res.status_code == 200
    assert "text/markdown" in export_res.headers["Content-Type"]
    assert "attachment" in export_res.headers["Content-Disposition"]
    assert ".md" in unquote(export_res.headers["Content-Disposition"])

    md_text = export_res.content.decode("utf-8")
    assert "# 初一数学随堂达标卷" in md_text
    assert "满分" in md_text
    assert "考试时间" in md_text
    assert "班级：" in md_text
    assert "参考答案与解析" in md_text
    assert "参考答案速查" in md_text
    assert "试题详细解析" in md_text


def test_export_word_docx_stream(client: TestClient):
    """测试真实 Word (.docx) 导出文件流与文档结构解析。"""
    _, teacher_h = _init_auth(client)
    _seed_bank(client, teacher_h)

    gen_res = client.post(
        "/api/v1/papers/generate",
        headers=teacher_h,
        json={
            "title": "期中模拟检测标准试卷",
            "constraint": {
                "type_distribution": {"choice_single": 2, "fill": 1, "solution": 1},
                "total_score": 40.0,
            },
        },
    ).json()
    paper_id = gen_res["paper_id"]

    # 调用 Word 导出
    export_res = client.get(f"/api/v1/papers/{paper_id}/export?format=word", headers=teacher_h)
    assert export_res.status_code == 200
    assert "application/vnd.openxmlformats-officedocument.wordprocessingml.document" in export_res.headers["Content-Type"]
    assert ".docx" in unquote(export_res.headers["Content-Disposition"])

    # 用 python-docx 解析二进制文件流
    doc = docx.Document(io.BytesIO(export_res.content))
    full_text = "\n".join(p.text for p in doc.paragraphs)

    assert "期中模拟检测标准试卷" in full_text
    assert "考试时长" in full_text
    assert "参考答案与解析" in full_text
    assert "试题详细解析与步骤" in full_text

    # 验证答案表格存在且有效
    assert len(doc.tables) >= 1
    table = doc.tables[0]
    headers = [cell.text for cell in table.rows[0].cells]
    assert "题号" in headers
    assert "参考答案" in headers
    assert len(table.rows) == 5  # 1 表头 + 4 道题


def test_release_diagram_stays_on_frozen_paper_after_edit(client: TestClient):
    _, headers = _init_auth(client)
    code = "CN-M7B-01-01-04"
    item = examples("7B")[code]
    created = client.post("/api/v1/questions/", headers=headers, json={
        "stem": item["stem"], "question_type": "fill", "answer": item["answer"],
    })
    assert created.status_code == 201
    question_id = created.json()["id"]
    path = f"/api/v1/public/diagrams/{code}.svg"
    image = client.get(path)
    assert image.status_code == 200 and image.headers["content-type"] == "image/svg+xml"
    assert "<svg " in image.text and "直角三角形" in image.text
    assert client.get("/api/v1/public/diagrams/LOCAL.svg").status_code == 404
    assert client.get(f"/api/v1/questions/{question_id}", headers=headers).json()["diagram"] == path
    generated = client.post("/api/v1/papers/generate", headers=headers, json={
        "title": "题图随卷保存", "constraint": {"type_distribution": {"fill": 1}},
    })
    assert generated.status_code == 200
    paper = f"/api/v1/papers/{generated.json()['paper_id']}"
    edited = client.patch(f"/api/v1/questions/{question_id}", headers=headers, json={"stem": "教师改写题干"})
    assert edited.status_code == 200
    assert client.get(f"/api/v1/questions/{question_id}", headers=headers).json()["diagram"] is None
    view = client.get(paper, headers=headers).json()["questions"][0]
    assert view["stem"] == item["stem"] and view["diagram"] == path
    word = client.get(f"{paper}/export?format=word", headers=headers)
    assert word.status_code == 200
    assert len(docx.Document(io.BytesIO(word.content)).inline_shapes) == 1
    markdown = client.get(f"{paper}/export?format=markdown", headers=headers)
    assert markdown.status_code == 200
    payload = markdown.text.split("data:image/png;base64,", 1)[1].split(")", 1)[0]
    with Image.open(io.BytesIO(b64decode(payload))) as png:
        assert png.format == "PNG"
        png.verify()


@pytest.mark.parametrize("paper_mode", ["generate", "add", "replace"])
def test_export_freezes_aggregate_question_and_retains_media(
    client: TestClient, tmp_path: Path, monkeypatch, paper_mode,
):
    monkeypatch.setattr(settings, "media_root", str(tmp_path))
    monkeypatch.setattr(settings, "media_base_url", "https://cdn.example.org/assets")
    _, teacher_h = _init_auth(client)

    def upload(name, color):
        image = io.BytesIO()
        Image.new("RGB", (4, 4), color).save(image, "PNG")
        response = client.post(
            "/api/v1/media/upload", headers=teacher_h,
            files={"file": (f"{name}.png", image.getvalue(), "image/png")},
        )
        assert response.status_code == 200
        return response.json()

    stem_image = upload("stem", "red")
    option_image = upload("option", "green")
    analysis_image = upload("analysis", "blue")
    data = {
        "stem": "快照题面 $x^2$",
        "question_type": "choice_single",
        "options": [f"A. 旧选项 ![选项配图]({option_image['url']})"],
        "sub_questions": [{
            "label": "(1)", "stem": "独立小问", "score": 0.25, "answer": "独立小问答案",
            "analysis": "独立小问解析",
        }],
        "answers": [{"blank_index": 2, "answer_text": "原第二空答案"}],
        "analysis": "主解析快照",
        "media_items": [
            {"media_id": stem_image["id"], "usage_type": "stem", "caption": "题干配图"},
            {"media_id": analysis_image["id"], "usage_type": "analysis", "caption": "解析配图"},
        ],
    }
    q = client.post("/api/v1/questions/", headers=teacher_h, json=data)
    assert q.status_code == 201
    question_id = q.json()["id"]
    if paper_mode == "generate":
        generated = client.post(
            "/api/v1/papers/generate", headers=teacher_h,
            json={"constraint": {"type_distribution": {"choice_single": 1}, "total_score": 0.25}},
        )
        assert generated.status_code == 200
        paper_id = generated.json()["paper_id"]
        pq_id = generated.json()["questions"][0]["id"]
    else:
        paper = client.post("/api/v1/papers/", headers=teacher_h, json={"title": "快照测试"})
        assert paper.status_code == 201
        paper_id = paper.json()["id"]
        add_id = question_id
        if paper_mode == "replace":
            previous = client.post("/api/v1/questions/", headers=teacher_h, json={"stem": "被替换题干"})
            assert previous.status_code == 201
            add_id = previous.json()["id"]
        added = client.post(
            f"/api/v1/papers/{paper_id}/questions", headers=teacher_h,
            json={"question_id": add_id, "score": 0.25},
        )
        assert added.status_code == 201
        pq_id = added.json()["id"]
        if paper_mode == "replace":
            replaced = client.post(
                f"/api/v1/papers/{paper_id}/questions/{pq_id}/replace", headers=teacher_h,
                json={"target_question_id": question_id},
            )
            assert replaced.status_code == 200

    patched = client.patch(
        f"/api/v1/questions/{question_id}", headers=teacher_h,
        json={
            "stem": "新题干不应出现", "options": [], "sub_questions": [], "answers": [],
            "analysis": None, "media_items": [],
        },
    )
    assert patched.status_code == 200
    for image in (stem_image, option_image, analysis_image):
        assert client.delete(f"/api/v1/media/{image['id']}", headers=teacher_h).status_code == 400

    path = f"/api/v1/papers/{paper_id}/export"
    markdown = client.get(path, params={"format": "markdown"}, headers=teacher_h)
    word = client.get(path, params={"format": "word"}, headers=teacher_h)
    assert markdown.status_code == word.status_code == 200
    doc = docx.Document(io.BytesIO(word.content))
    word_text = "\n".join(p.text for p in doc.paragraphs)
    for token in ("快照题面", "旧选项", "独立小问", "独立小问答案", "独立小问解析",
                  "原第二空答案", "主解析快照", "题干配图", "选项配图", "解析配图", "0.25"):
        assert token in markdown.text
        assert token in word_text
    for token in ("新题干不应出现", "被替换题干"):
        assert token not in markdown.text
        assert token not in word_text
    assert len(doc.inline_shapes) == 3
    assert markdown.text.index("题干配图") < markdown.text.index("参考答案与解析") < markdown.text.index("解析配图")
    assert word_text.index("题干配图") < word_text.index("参考答案与解析") < word_text.index("解析配图")

    removed = client.delete(f"/api/v1/papers/{paper_id}/questions/{pq_id}", headers=teacher_h)
    assert removed.status_code == 200
    for image in (stem_image, option_image, analysis_image):
        assert client.delete(f"/api/v1/media/{image['id']}", headers=teacher_h).status_code == 200


def test_snapshot_migration_preserves_legacy_text_and_backup_restores_new_rows(tmp_path: Path):
    backend_root = Path(__file__).resolve().parents[1]
    db_path = tmp_path / "mathbank.db"
    db_url = f"sqlite:///{db_path.as_posix()}"
    config = Config(str(backend_root / "alembic.ini"))
    config.set_main_option("script_location", str(backend_root / "alembic"))
    config.set_main_option("sqlalchemy.url", db_url)
    command.upgrade(config, "0006_question_knowledge_unique_and_media_integrity")
    db = create_engine(db_url)
    try:
        with db.begin() as conn:
            conn.execute(text("INSERT INTO questions (id, stem, question_type) VALUES (1, '现题题面', 'CHOICE_SINGLE')"))
            conn.execute(text("INSERT INTO papers (id, title) VALUES (1, '老卷')"))
            conn.execute(text(
                "INSERT INTO paper_questions (id, paper_id, question_id, stem_snapshot) "
                "VALUES (1, 1, 1, '历史题面'), (2, 1, 1, '待生成快照')"
            ))
        command.upgrade(config, "head")
        media_root = tmp_path / "media"
        media_root.mkdir()
        image_path = media_root / "diagram.png"
        Image.new("RGB", (4, 4), "red").save(image_path)
        expected = image_path.read_bytes()
        with Session(db) as session:
            legacy = session.get(PaperQuestion, 1)
            assert legacy.stem_snapshot == "历史题面"
            assert legacy.details_snapshot is None
            media = MediaResource(
                uuid="test-diagram", original_name=image_path.name, storage_path=image_path.name,
                access_url="/static/diagram.png", file_size=len(expected), mime_type="image/png",
            )
            session.add(media)
            session.flush()
            session.add(QuestionMedia(question_id=1, media_id=media.id, usage_type=MediaUsageType.STEM))
            session.flush()
            capture_paper_snapshots(session, [(session.get(PaperQuestion, 2), session.get(Question, 1))])
            session.commit()
    finally:
        db.dispose()

    backup_dir = tmp_path / "backups"
    backup = create_backup(backup_dir=backup_dir, media_root=media_root, custom_db_path=db_path)
    image_path.unlink()
    restored_path = tmp_path / "restored.db"
    restore = restore_from_backup(
        backup_dir / backup.filename, target_db_path=restored_path, target_media_root=media_root,
    )
    assert restore.status == "success"
    assert image_path.read_bytes() == expected
    restored_db = create_engine(f"sqlite:///{restored_path.as_posix()}")
    try:
        with Session(restored_db) as session:
            assert session.get(PaperQuestion, 1).stem_snapshot == "历史题面"
            captured = session.get(PaperQuestion, 2)
            assert captured.stem_snapshot == "现题题面"
            assert captured.details_snapshot["question_type"] == "choice_single"
            media = session.exec(select(PaperQuestionMedia)).one()
            assert (media.paper_question_id, media.storage_path) == (2, "diagram.png")
    finally:
        restored_db.dispose()
