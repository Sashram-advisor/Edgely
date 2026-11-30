"""Request and response models for a seeded practice quiz."""

from __future__ import annotations

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field


class QuizOption(BaseModel):
    key: str
    text: str


class QuizQuestionOut(BaseModel):
    """A question the learner can answer. The correct key stays on the server."""

    id: int
    certification_id: int
    type: str
    stem: str
    options: list[QuizOption]
    difficulty: str | None = None


class QuizAnswerIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_id: int = Field(gt=0)
    selected: list[str] = Field(min_length=1)


class QuizSubmit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    certification_id: int = Field(gt=0)
    answers: list[QuizAnswerIn] = Field(min_length=1)


class QuizGrade(BaseModel):
    question_id: int
    stem: str
    selected: list[str]
    correct_keys: list[str]
    is_correct: bool
    explanation: str | None = None


class QuizResult(BaseModel):
    assessment_id: int
    certification_id: int
    correct: int
    total: int
    score: Decimal
    grades: list[QuizGrade]
