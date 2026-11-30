"""Score a seeded quiz and store the assessment.

The correct answer never leaves this module until the learner has submitted.
Multiple-choice and true/false questions store {"key": "B"}.
Multiple-response questions store {"keys": ["A", "C"]}.
"""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import quiz as repo
from app.schemas.quiz import QuizSubmit


def expected_keys(correct_answer: Any) -> set[str]:
    payload = repo.as_json(correct_answer)
    if not isinstance(payload, dict):
        return set()
    if isinstance(payload.get("keys"), list):
        return {str(key) for key in payload["keys"]}
    if payload.get("key") is not None:
        return {str(payload["key"])}
    return set()


def is_correct(correct_answer: Any, selected: list[str]) -> bool:
    expected = expected_keys(correct_answer)
    return bool(expected) and expected == {str(key) for key in selected}


def _options(value: Any) -> list[dict[str, str]]:
    payload = repo.as_json(value)
    if not isinstance(payload, list):
        return []
    return [{"key": str(item["key"]), "text": str(item["text"])} for item in payload]


async def list_questions(db: AsyncSession, certification_id: int) -> list[dict[str, Any]]:
    rows = await repo.list_approved(db, certification_id)
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No approved questions for this certification",
        )
    return [
        {
            "id": int(row["id"]),
            "certification_id": int(row["certification_id"]),
            "type": row["type"],
            "stem": row["stem"],
            "options": _options(row["options"]),
            "difficulty": row["difficulty"],
        }
        for row in rows
    ]


async def submit_quiz(db: AsyncSession, user_id: int, body: QuizSubmit) -> dict[str, Any]:
    by_id = {
        int(row["id"]): row
        for row in await repo.approved_by_ids(
            db, body.certification_id, [answer.question_id for answer in body.answers]
        )
    }
    missing = [answer.question_id for answer in body.answers if answer.question_id not in by_id]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="One or more questions are not part of this certification's approved quiz",
        )

    grades: list[dict[str, Any]] = []
    correct_count = 0
    for answer in body.answers:
        row = by_id[answer.question_id]
        correct = is_correct(row["correct_answer"], answer.selected)
        correct_count += int(correct)
        grades.append(
            {
                "question_id": answer.question_id,
                "stem": row["stem"],
                "selected": answer.selected,
                "correct_keys": sorted(expected_keys(row["correct_answer"])),
                "is_correct": correct,
                "explanation": row["explanation"],
            }
        )

    total = len(body.answers)
    score = (Decimal(correct_count) / Decimal(total) * Decimal(100)).quantize(
        Decimal("0.01"), rounding=ROUND_HALF_UP
    )

    try:
        assessment_id = await repo.insert_assessment(db, user_id, body.certification_id, score)
        for grade in grades:
            selected = grade["selected"]
            stored = {"key": selected[0]} if len(selected) == 1 else {"keys": selected}
            await repo.insert_attempt(
                db,
                assessment_id,
                user_id,
                grade["question_id"],
                stored,
                grade["is_correct"],
            )
        await db.commit()
    except Exception:
        await db.rollback()
        raise

    return {
        "assessment_id": assessment_id,
        "certification_id": body.certification_id,
        "correct": correct_count,
        "total": total,
        "score": score,
        "grades": grades,
    }
