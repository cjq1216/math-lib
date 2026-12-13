"""学生公开图谱只读发行版课程，不访问机构数据库和教师会话。"""

from functools import cache

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, TypeAdapter

from app.api.v1 import diagrams
from app.curriculum_v0009 import curriculum_levels
from app.practice_v0011 import LEVELS, VOLUMES, example_hints, examples, exercises
from app.services.diagrams import diagram_url

router = APIRouter()
router.include_router(diagrams.router)


class PublicExample(BaseModel):
    level: str
    stem: str
    options: list[str] = Field(default_factory=list)
    hint: str
    analysis: str
    answer: str
    diagram: str | None = None


@router.get("/knowledge/{code}/examples")
def public_examples(code: str, response: Response) -> list[PublicExample]:
    volume = code[4:6]
    if volume not in VOLUMES or code not in examples(volume):
        raise HTTPException(status_code=404, detail="未找到该考点的练习")
    response.headers["Cache-Control"] = "public, max-age=3600"
    original = examples(volume)[code]
    return [
        PublicExample(level="例题", hint=example_hints()[code],
                      diagram=diagram_url(original["stem"]), **original),
        *(PublicExample(level=level, diagram=diagram_url(item["stem"]), **item)
          for level, item in zip(LEVELS, exercises(volume)[code], strict=True)),
    ]


class PublicTopic(BaseModel):
    id: int
    code: str
    name: str
    grade: int
    semester: str
    chapter: str | None
    section: str | None
    children: list["PublicTopic"]


@cache
def _public_tree() -> bytes:
    roots: list[PublicTopic] = []
    by_code: dict[str, PublicTopic] = {}
    for depth, rows in enumerate(curriculum_levels()):
        for row in rows:
            code = row["code"]
            topic = PublicTopic(id=len(by_code) + 1, children=[], **row)
            by_code[code] = topic
            if depth:
                by_code[code.rsplit("-", 1)[0]].children.append(topic)
            else:
                roots.append(topic)
    return TypeAdapter(list[PublicTopic]).dump_json(roots)


@router.get("/knowledge/tree", response_model=list[PublicTopic])
def public_knowledge_tree() -> Response:
    """读取标准课程目录。序号仅在当前快照内有效，分享链接使用编码。"""
    return Response(_public_tree(), media_type="application/json", headers={
        "Cache-Control": "public, max-age=3600",
    })
