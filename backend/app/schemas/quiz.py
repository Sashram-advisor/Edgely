"""Request and response models for practice quizzes (checklist F2).

Answer shapes follow the seed data (Dummy Data 001 to 006) and questions.correct_answer:

* multiple_choice, true_false  ->  {"key": "B"}
* multiple_response            ->  {"keys": ["A", "C"]}

A question sent to the learner never carries correct_answer or explanation;
both are returned only after the quiz is submitted.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

# assessments.type values used by the seed data.
AssessmentType = Literal["concept_quiz", "mock_exam", "diagnostic"]

QuestionType = Literal["multiple_choice", "multiple_response", "true_false"]

MAX_QUESTIONS = 50
DEFAULT_QUESTIONS = 10


class Answer(BaseModel):
    """A selected answer. Send key for single-answer questions, keys for multiple_response."""

    model_config = ConfigDict(extra="forbid")

    key: str | None = Field(default=None, min_length=1, max_length=8)
    keys: list[str] | None = Field(default=None, max_length=26)

    @model_validator(mode="after")
    def _one_shape(self) -> Answer:
        if (self.key is None) == (self.keys is None):
            raise ValueError("send exactly one of key or keys")
        return self


class TopicOut(BaseModel):
    exam_domain_id: int
    name: str
    question_count: int


class QuizStart(BaseModel):
    """Body of POST /quiz. Only certification_id is required."""

    model_config = ConfigDict(extra="forbid")

    certification_id: int = Field(gt=0)
    exam_domain_id: int | None = Field(default=None, gt=0)
    question_count: int = Field(default=DEFAULT_QUESTIONS, ge=1, le=MAX_QUESTIONS)
    type: AssessmentType = "concept_quiz"


class QuestionOption(BaseModel):
    key: str
    text: str


class QuizQuestion(BaseModel):
    id: int
    type: QuestionType
    stem: str
    options: list[QuestionOption]
    exam_domain_id: int | None = None
    exam_domain_name: str | None = None
    difficulty: str | None = None


class QuizOut(BaseModel):
    assessment_id: int
    certification_id: int
    certification_name: str
    type: AssessmentType
    started_at: datetime
    questions: list[QuizQuestion]


class SubmittedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_id: int = Field(gt=0)
    # null = skipped; graded as incorrect.
    selected_answer: Answer | None = None
    time_spent_seconds: int | None = Field(default=None, ge=0, le=86_400)


class QuizSubmit(BaseModel):
    """Body of POST /assessments/{id}/submit: one entry per question, each question once."""

    model_config = ConfigDict(extra="forbid")

    answers: list[SubmittedAnswer] = Field(min_length=1, max_length=MAX_QUESTIONS)

    @model_validator(mode="after")
    def _unique_questions(self) -> QuizSubmit:
        ids = [a.question_id for a in self.answers]
        if len(ids) != len(set(ids)):
            raise ValueError("each question may be answered only once")
        return self


class QuestionResult(BaseModel):
    question_id: int
    type: QuestionType
    stem: str
    options: list[QuestionOption]
    exam_domain_id: int | None = None
    exam_domain_name: str | None = None
    selected_answer: dict[str, Any] | None = None
    correct_answer: dict[str, Any]
    is_correct: bool
    explanation: str | None = None


class DomainScore(BaseModel):
    exam_domain_id: int
    name: str
    correct: int
    answered: int
    # Mastery across every attempt the learner has made in this domain, after this quiz.
    mastery_score: float


class AssessmentSummary(BaseModel):
    id: int
    certification_id: int
    certification_name: str
    type: str
    started_at: datetime
    completed_at: datetime | None = None
    # float, not Decimal, so the JSON carries a number rather than a string.
    score: float | None = None
    answered: int
    correct: int


class AssessmentResult(AssessmentSummary):
    questions: list[QuestionResult]
    domains: list[DomainScore]
