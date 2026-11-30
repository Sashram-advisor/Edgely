"""SQL for approved practice questions and the quiz attempt that records a score."""

from __future__ import annotations

import json
from decimal import Decimal
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import execute, fetch_all, fetch_one


def as_json(value: Any) -> Any:
    """asyncpg usually returns JSONB already decoded. A string is decoded once."""
    if isinstance(value, str):
        return json.loads(value)
    return value


async def list_approved(db: AsyncSession, certification_id: int, limit: int = 10) -> list[dict[str, Any]]:
    return await fetch_all(
        db,
        """
        SELECT id, certification_id, type, stem, options, difficulty
        FROM questions
        WHERE certification_id = :certification_id
          AND review_status = 'approved'
        ORDER BY id
        LIMIT :limit
        """,
        {"certification_id": certification_id, "limit": limit},
    )


async def approved_by_ids(
    db: AsyncSession, certification_id: int, question_ids: list[int]
) -> list[dict[str, Any]]:
    placeholders = ", ".join(f":id{index}" for index in range(len(question_ids)))
    params: dict[str, Any] = {"certification_id": certification_id}
    params.update({f"id{index}": question_id for index, question_id in enumerate(question_ids)})
    return await fetch_all(
        db,
        f"""
        SELECT id, stem, options, correct_answer, explanation
        FROM questions
        WHERE certification_id = :certification_id
          AND review_status = 'approved'
          AND id IN ({placeholders})
        """,
        params,
    )


async def insert_assessment(
    db: AsyncSession, user_id: int, certification_id: int, score: Decimal
) -> int:
    row = await fetch_one(
        db,
        """
        INSERT INTO assessments (user_id, certification_id, type, started_at, completed_at, score)
        VALUES (:user_id, :certification_id, 'quiz', now(), now(), :score)
        RETURNING id
        """,
        {"user_id": user_id, "certification_id": certification_id, "score": score},
    )
    if row is None:
        raise RuntimeError("assessment insert did not return an id")
    return int(row["id"])


async def insert_attempt(
    db: AsyncSession,
    assessment_id: int,
    user_id: int,
    question_id: int,
    selected_answer: dict[str, Any],
    is_correct: bool,
) -> None:
    await execute(
        db,
        """
        INSERT INTO attempts (
            assessment_id, user_id, question_id, selected_answer, is_correct, answered_at
        )
        VALUES (
            :assessment_id, :user_id, :question_id, CAST(:selected_answer AS jsonb),
            :is_correct, now()
        )
        """,
        {
            "assessment_id": assessment_id,
            "user_id": user_id,
            "question_id": question_id,
            "selected_answer": json.dumps(selected_answer),
            "is_correct": is_correct,
        },
    )
