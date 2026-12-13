"""试卷与智能组卷 API schema。"""

from datetime import datetime

from pydantic import Field, field_validator, model_validator

from app.models.paper import PaperStatus
from app.models.question import QuestionType
from app.schemas.common import StrictSchema


class PaperConstraint(StrictSchema):
    total_score: float = Field(default=100.0, gt=0, allow_inf_nan=False)
    duration_minutes: int = Field(default=90, ge=1)
    type_distribution: dict[str, int] = Field(default_factory=dict)
    difficulty_ratio: dict[str, float] = Field(default_factory=dict)
    required_kps: list[int] = Field(default_factory=list)
    forbidden_kps: list[int] = Field(default_factory=list)
    seed: int | None = None
    type_scores: dict[str, float] | None = None

    @model_validator(mode="after")
    def validate_constraints(self):
        overlap = set(self.required_kps) & set(self.forbidden_kps)
        if overlap:
            raise ValueError("必含知识点和禁含知识点不能重叠")
        valid_types = {kind.value for kind in QuestionType}
        scores = self.type_scores or {}
        if (self.type_distribution.keys() | scores.keys()) - valid_types:
            raise ValueError("题型数量或分值中包含无效题型")
        if any(count < 0 for count in self.type_distribution.values()):
            raise ValueError("题型数量不能为负数")
        if self.difficulty_ratio.keys() - {"1", "2", "3", "4", "5"}:
            raise ValueError("难度等级只能为 1 至 5")
        if any(not 0 <= ratio < float("inf") for ratio in self.difficulty_ratio.values()):
            raise ValueError("难度比例必须是有限的非负数")
        if self.difficulty_ratio and not any(self.difficulty_ratio.values()):
            raise ValueError("难度比例之和必须大于 0")
        if any(not 0 < score < float("inf") for score in scores.values()):
            raise ValueError("题型分值必须是有限的正数")
        if scores and any(
            count > 0 and kind not in scores for kind, count in self.type_distribution.items()
        ):
            raise ValueError("必须为每个选用的题型指定分值")
        return self


class PaperCreate(StrictSchema):
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    total_score: float = Field(default=100.0, gt=0)
    duration_minutes: int = Field(default=90, ge=1)
    grade: int | None = Field(default=None, ge=7, le=9)
    semester: str | None = Field(default=None, max_length=16)
    tags: list[str] | None = None
    constraint: dict | None = None


class PaperGenerateRequest(StrictSchema):
    title: str = Field(default="智能组卷", min_length=1, max_length=255)
    constraint: PaperConstraint


class PaperSummary(StrictSchema):
    id: int
    title: str
    total_score: float
    duration_minutes: int
    status: PaperStatus
    question_count: int
    created_at: datetime


class PaperQuestionRead(StrictSchema):
    diagram: str | None = None
    id: int
    display_order: int
    section: str | None = None
    score: float
    stem: str
    answer: str | None = None
    analysis: str | None = None
    options: list[str] | None = None


class PaperRead(StrictSchema):
    id: int
    title: str
    description: str | None = None
    total_score: float
    duration_minutes: int
    status: PaperStatus
    is_frozen: bool
    questions: list[PaperQuestionRead]


class PaperGenerateQuestion(StrictSchema):
    id: int
    display_order: int
    section: str | None = None
    score: float
    stem: str


class PaperGenerateResponse(StrictSchema):
    paper_id: int
    question_count: int
    total_score: float
    questions: list[PaperGenerateQuestion]


class PaperQuestionUpdatePayload(StrictSchema):
    score: float | None = Field(default=None, gt=0, allow_inf_nan=False)
    section: str | None = None
    display_order: int | None = Field(default=None, ge=1)

    @field_validator("score", "display_order")
    @classmethod
    def reject_explicit_null(cls, value):
        if value is None:
            raise ValueError("该字段不能为空；不修改时请省略")
        return value


class PaperQuestionReplaceRequest(StrictSchema):
    target_question_id: int | None = Field(default=None, gt=0)


class PaperQuestionAddRequest(StrictSchema):
    question_id: int = Field(gt=0)
    score: float = Field(default=5.0, gt=0, allow_inf_nan=False)
    section: str | None = None


class PaperQuestionOrderItem(StrictSchema):
    paper_question_id: int = Field(gt=0)
    display_order: int = Field(ge=1)


class PaperQuestionsReorderRequest(StrictSchema):
    items: list[PaperQuestionOrderItem]


class ExportRequest(StrictSchema):
    format: str = Field(default="word", pattern="^(word|markdown)$")
