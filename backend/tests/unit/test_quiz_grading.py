"""Quiz grading rules (F2) as pure functions: no database, no HTTP."""

from __future__ import annotations

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.schemas.quiz import Answer, QuizStart, QuizSubmit
from app.services.quiz_service import answer_keys, is_correct, percent, validate_answer

OPTIONS = [{"key": k, "text": k} for k in "ABCD"]
SINGLE = {"id": 1, "type": "multiple_choice", "options": OPTIONS, "correct_answer": {"key": "B"}}
MULTI = {"id": 2, "type": "multiple_response", "options": OPTIONS, "correct_answer": {"keys": ["A", "C"]}}
TRUE_FALSE = {
    "id": 3,
    "type": "true_false",
    "options": [{"key": "T", "text": "True"}, {"key": "F", "text": "False"}],
    "correct_answer": {"key": "F"},
}


def test_answer_keys_reads_both_shapes() -> None:
    assert answer_keys({"key": "B"}) == {"B"}
    assert answer_keys({"keys": ["C", "A"]}) == {"A", "C"}
    assert answer_keys(None) == frozenset()
    assert answer_keys({}) == frozenset()


@pytest.mark.parametrize(
    ("question", "answer", "expected"),
    [
        (SINGLE, Answer(key="B"), True),
        (SINGLE, Answer(key="A"), False),
        (TRUE_FALSE, Answer(key="F"), True),
        (TRUE_FALSE, Answer(key="T"), False),
        (MULTI, Answer(keys=["C", "A"]), True),  # order does not matter
        (MULTI, Answer(keys=["A"]), False),  # partial is wrong
        (MULTI, Answer(keys=["A", "B", "C"]), False),  # extra is wrong
        (SINGLE, None, False),  # skipped
    ],
)
def test_grading(question: dict, answer: Answer | None, expected: bool) -> None:
    assert is_correct(question, validate_answer(question, answer)) is expected


def test_multi_answer_is_stored_sorted_and_deduplicated() -> None:
    assert validate_answer(MULTI, Answer(keys=["C", "A", "C"])) == {"keys": ["A", "C"]}


@pytest.mark.parametrize(
    ("question", "answer"),
    [
        (SINGLE, Answer(keys=["B"])),  # wrong shape for a single-answer question
        (MULTI, Answer(key="A")),  # wrong shape for multiple_response
        (SINGLE, Answer(key="E")),  # no such option
        (TRUE_FALSE, Answer(key="A")),
    ],
)
def test_invalid_answers_are_422(question: dict, answer: Answer) -> None:
    with pytest.raises(HTTPException) as exc:
        validate_answer(question, answer)
    assert exc.value.status_code == 422


def test_percent() -> None:
    assert percent(2, 3) == 66.67
    assert percent(1, 3) == 33.33
    assert percent(0, 0) == 0.0
    assert percent(5, 5) == 100.0


def test_answer_needs_exactly_one_shape() -> None:
    with pytest.raises(ValidationError):
        Answer()
    with pytest.raises(ValidationError):
        Answer(key="A", keys=["A"])


def test_submit_rejects_duplicate_questions() -> None:
    with pytest.raises(ValidationError):
        QuizSubmit(answers=[{"question_id": 1}, {"question_id": 1}])


@pytest.mark.parametrize("count", [0, 51])
def test_question_count_is_bounded(count: int) -> None:
    with pytest.raises(ValidationError):
        QuizStart(certification_id=1, question_count=count)
