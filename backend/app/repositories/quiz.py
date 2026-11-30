"""SQL for practice quizzes: questions, assessments, attempts and progress.

Plain queries over app.core.db helpers. Grading and the rules about who may do
what live in services/quiz_service.py.

Only questions with review_status = 'approved' are ever served or graded;
pending_review and rejected questions from the seed stay invisible.
"""

from __future__ import annotations

import json
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import execute, fetch_all, fetch_one

APPROVED = "approved"

_QUESTION_COLUMNS = """
    q.id,
    q.certification_id,
    q.type,
    q.stem,
    q.options,
    q.correct_answer,
    q.explanation,
    q.difficulty,
    q.exam_domain_id,
    d.name AS exam_domain_name
"""


def _json(value: Any) -> Any:
    """JSONB arrives decoded with SQLAlchemy's asyncpg dialect; accept a string too."""
    return json.loads(value) if isinstance(value, str) else value


def _decode(row: dict[str, Any]) -> dict[str, Any]:
    for column in ("options", "correct_answer", "selected_answer"):
        if column in row:
            row[column] = _json(row[column])
    return row


async def get_active_certification(db: AsyncSession, certification_id: int) -> dict[str, Any] | None:
    return await fetch_one(
        db,
        "SELECT id, name FROM certifications WHERE id = :id AND is_active",
        {"id": certification_id},
    )


async def get_domain(db: AsyncSession, exam_domain_id: int) -> dict[str, Any] | None:
    return await fetch_one(
        db,
        "SELECT id, certification_id, name FROM exam_domains WHERE id = :id",
        {"id": exam_domain_id},
    )


async def list_topics(db: AsyncSession, certification_id: int) -> list[dict[str, Any]]:
    """Exam domains of a certification that have at least one approved question."""
    return await fetch_all(
        db,
        """
        SELECT d.id AS exam_domain_id, d.name, COUNT(q.id) AS question_count
        FROM exam_domains d
        JOIN questions q ON q.exam_domain_id = d.id AND q.review_status = :approved
        WHERE d.certification_id = :certification_id
        GROUP BY d.id, d.name
        ORDER BY d.name, d.id
        """,
        {"certification_id": certification_id, "approved": APPROVED},
    )


async def pick_questions(
    db: AsyncSession, certification_id: int, exam_domain_id: int | None, limit: int
) -> list[dict[str, Any]]:
    """Up to `limit` approved questions in random order, optionally from one domain."""
    rows = await fetch_all(
        db,
        f"""
        SELECT {_QUESTION_COLUMNS}
        FROM questions q
        LEFT JOIN exam_domains d ON d.id = q.exam_domain_id
        WHERE q.certification_id = :certification_id
          AND q.review_status = :approved
          AND (CAST(:domain_id AS BIGINT) IS NULL OR q.exam_domain_id = :domain_id)
        ORDER BY random()
        LIMIT :limit
        """,
        {
            "certification_id": certification_id,
            "domain_id": exam_domain_id,
            "approved": APPROVED,
            "limit": limit,
        },
    )
    return [_decode(r) for r in rows]


async def get_questions(db: AsyncSession, certification_id: int, question_ids: list[int]) -> list[dict[str, Any]]:
    """Approved questions of this certification among question_ids. Others are simply absent."""
    rows = await fetch_all(
        db,
        f"""
        SELECT {_QUESTION_COLUMNS}
        FROM questions q
        LEFT JOIN exam_domains d ON d.id = q.exam_domain_id
        WHERE q.certification_id = :certification_id
          AND q.review_status = :approved
          AND q.id = ANY(CAST(:ids AS BIGINT[]))
        """,
        {"certification_id": certification_id, "approved": APPROVED, "ids": question_ids},
    )
    return [_decode(r) for r in rows]


async def insert_assessment(db: AsyncSession, *, user_id: int, certification_id: int, type_: str) -> dict[str, Any]:
    row = await fetch_one(
        db,
        """
        INSERT INTO assessments (user_id, certification_id, type, started_at)
        VALUES (:user_id, :certification_id, :type, now())
        RETURNING id, started_at
        """,
        {"user_id": user_id, "certification_id": certification_id, "type": type_},
    )
    assert row is not None
    return row


_SUMMARY_SQL = """
    SELECT
        a.id,
        a.certification_id,
        c.name AS certification_name,
        a.type,
        a.started_at,
        a.completed_at,
        a.score,
        COUNT(t.id) AS answered,
        COUNT(t.id) FILTER (WHERE t.is_correct) AS correct
    FROM assessments a
    JOIN certifications c ON c.id = a.certification_id
    LEFT JOIN attempts t ON t.assessment_id = a.id
"""


async def get_assessment_for_user(
    db: AsyncSession, assessment_id: int, user_id: int, *, for_update: bool = False
) -> dict[str, Any] | None:
    """The assessment row only if it belongs to user_id. Someone else's looks missing.

    for_update locks the row until commit, so two submissions cannot both grade it.
    """
    lock = "FOR UPDATE" if for_update else ""
    return await fetch_one(
        db,
        f"""
        SELECT id, user_id, certification_id, type, started_at, completed_at, score
        FROM assessments
        WHERE id = :id AND user_id = :user_id
        {lock}
        """,
        {"id": assessment_id, "user_id": user_id},
    )


async def get_summary_for_user(db: AsyncSession, assessment_id: int, user_id: int) -> dict[str, Any] | None:
    return await fetch_one(
        db,
        _SUMMARY_SQL
        + """
        WHERE a.id = :id AND a.user_id = :user_id
        GROUP BY a.id, c.name
        """,
        {"id": assessment_id, "user_id": user_id},
    )


async def list_summaries_for_user(db: AsyncSession, user_id: int, limit: int) -> list[dict[str, Any]]:
    return await fetch_all(
        db,
        _SUMMARY_SQL
        + """
        WHERE a.user_id = :user_id
        GROUP BY a.id, c.name
        ORDER BY a.started_at DESC, a.id DESC
        LIMIT :limit
        """,
        {"user_id": user_id, "limit": limit},
    )


_INSERT_ATTEMPT = """
    INSERT INTO attempts
        (assessment_id, user_id, question_id, selected_answer, is_correct, time_spent_seconds, answered_at)
    VALUES
        (:assessment_id, :user_id, :question_id, CAST(:selected_answer AS JSONB), :is_correct,
         :time_spent_seconds, now())
"""


async def insert_attempts(db: AsyncSession, rows: list[dict[str, Any]]) -> None:
    """Insert graded attempts. Runs inside the caller's transaction; the caller commits."""
    for row in rows:
        selected = row["selected_answer"]
        await execute(
            db,
            _INSERT_ATTEMPT,
            {**row, "selected_answer": None if selected is None else json.dumps(selected)},
        )


async def complete_assessment(db: AsyncSession, assessment_id: int, score: float) -> None:
    await fetch_one(
        db,
        "UPDATE assessments SET completed_at = now(), score = :score WHERE id = :id RETURNING id",
        {"id": assessment_id, "score": score},
    )


async def refresh_progress(db: AsyncSession, user_id: int, domain_ids: list[int]) -> None:
    """Recompute progress for these domains from every attempt the learner has made.

    mastery_score is the share of correct attempts (0-100) and questions_answered the
    attempt count, so the numbers on the dashboard always match the attempts table.
    """
    if not domain_ids:
        return
    await fetch_one(
        db,
        """
        WITH upserted AS (
            INSERT INTO progress (user_id, exam_domain_id, mastery_score, questions_answered, last_activity_at)
            SELECT
                t.user_id,
                q.exam_domain_id,
                ROUND(100.0 * COUNT(*) FILTER (WHERE t.is_correct) / COUNT(*), 2),
                COUNT(*),
                MAX(t.answered_at)
            FROM attempts t
            JOIN questions q ON q.id = t.question_id
            WHERE t.user_id = :user_id
              AND q.exam_domain_id = ANY(CAST(:domain_ids AS BIGINT[]))
            GROUP BY t.user_id, q.exam_domain_id
            ON CONFLICT (user_id, exam_domain_id) DO UPDATE SET
                mastery_score = EXCLUDED.mastery_score,
                questions_answered = EXCLUDED.questions_answered,
                last_activity_at = EXCLUDED.last_activity_at
            RETURNING 1
        )
        SELECT COUNT(*) FROM upserted
        """,
        {"user_id": user_id, "domain_ids": domain_ids},
    )


async def get_progress(db: AsyncSession, user_id: int, domain_ids: list[int]) -> dict[int, float]:
    if not domain_ids:
        return {}
    rows = await fetch_all(
        db,
        """
        SELECT exam_domain_id, mastery_score
        FROM progress
        WHERE user_id = :user_id AND exam_domain_id = ANY(CAST(:domain_ids AS BIGINT[]))
        """,
        {"user_id": user_id, "domain_ids": domain_ids},
    )
    return {int(r["exam_domain_id"]): float(r["mastery_score"]) for r in rows}


async def list_attempt_details(db: AsyncSession, assessment_id: int) -> list[dict[str, Any]]:
    """Every attempt of an assessment with its question, in the order answered."""
    rows = await fetch_all(
        db,
        f"""
        SELECT
            {_QUESTION_COLUMNS},
            t.selected_answer,
            t.is_correct
        FROM attempts t
        JOIN questions q ON q.id = t.question_id
        LEFT JOIN exam_domains d ON d.id = q.exam_domain_id
        WHERE t.assessment_id = :assessment_id
        ORDER BY t.id
        """,
        {"assessment_id": assessment_id},
    )
    return [_decode(r) for r in rows]
