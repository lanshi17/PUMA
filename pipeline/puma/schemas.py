from typing import Literal

from pydantic import BaseModel, Field, field_validator

Strategy = Literal["direct_vqa", "rag_vqa", "staged_agent", "tool_vqa"]
STRATEGIES = ["direct_vqa", "rag_vqa", "staged_agent", "tool_vqa"]


class AnswerRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    strategy: Strategy = "staged_agent"
    image_base64: str = Field(min_length=1, max_length=14_000_000)
    image_mime: Literal["image/png", "image/jpeg", "image/webp"]

    @field_validator("question")
    @classmethod
    def nonblank(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("问题不能为空")
        return value.strip()


class ExperimentRequest(BaseModel):
    split: Literal["validation", "test"] = "validation"
    strategies: list[Strategy] = Field(default_factory=lambda: list(STRATEGIES), min_length=1, max_length=4)
    limit: int = Field(default=12, ge=1, le=200)
    selection_id: str | None = Field(default=None, max_length=100)

    @field_validator("strategies")
    @classmethod
    def unique(cls, value: list[str]) -> list[str]:
        if len(set(value)) != len(value):
            raise ValueError("策略不能重复")
        return value


class SelectionRequest(BaseModel):
    strategy: Strategy
