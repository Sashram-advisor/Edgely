"""Practice quiz rules (checklist F2): start a quiz, grade it, and keep progress current.

Flow
----
1. POST /quiz picks approved questions for a certification (optionally one exam
   domain), creates an assessments row, and returns the questions WITHOUT answers.
2. POST /assessments/{id}/submit grades every answer in one transaction: it
   writes the attempts, sets completed_at and score, and recomputes the
   learner's progress for each domain touched. A second submit is a 409.
3. GET /assessments/{id} replays a completed quiz with correct answers and
   explanations; GET /assessments/me lists the learner's quizzes.

There is no table linking an assessment to the questions it served, so submit
accepts any approved question of the assessment's certification. For practice
quizzes that is harmless: a learner can only grade themselves.
"""

from __future__ import annotations

from collections import defaultdict
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from fastapi import HTTPException, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.repositories import quiz as repo
from app.schemas.quiz import Answer, QuizStart, QuizSubmit

MAX_HISTORY = 50


def _unprocessable(message: str) -> HTTPException:
    # Literal 422: the constant's name differs between Starlette versions.
    return HTTPException(422, message)


def _not_found() -> HTTPException:
    return HTTPException(status.HTTP_404_NOT_FOUND, "Assessment not found")


# --------------------------------------------------------------------------
# Grading (pure functions, unit-tested without a database)
# --------------------------------------------------------------------------


def answer_keys(answer: dict[str, Any] | None) -> frozenset[str]:
    """The set of option keys in a stored or submitted answer ({"key": ..} or {"keys": [..]})."""
    if not answer:
        return frozenset()
    if isinstance(answer.get("keys"), list):
        return frozenset(str(k) for k in answer["keys"])
    if answer.get("key") is not None:
        return frozenset({str(answer["key"])})
    return frozenset()


def option_keys(options: list[dict[str, Any]] | None) -> frozenset[str]:
    return frozenset(str(o["key"]) for o in options or [] if "key" in o)


def validate_answer(question: dict[str, Any], answer: Answer | None) -> dict[str, Any] | None:
    """Check the answer's shape against the question; return it as stored in attempts.selected_answer."""
    if answer is None:
        return None
    multiple = question["type"] == "multiple_response"
    if multiple and answer.keys is None:
        raise _unprocessable(f"Question {question['id']} takes several answers: send keys, not key")
    if not multiple and answer.key is None:
        raise _unprocessable(f"Question {question['id']} takes one answer: send key, not keys")

    chosen = [answer.key] if answer.key is not None else list(answer.keys or [])
    unknown = set(chosen) - option_keys(question["options"])
    if unknown:
        raise _unprocessable(f"Question {question['id']} has no option {min(unknown)}")
    if multiple:
        return {"keys": sorted(set(chosen))}
    return {"key": answer.key}


def is_correct(question: dict[str, Any], selected: dict[str, Any] | None) -> bool:
    """All-or-nothing: the chosen keys must equal the correct keys exactly."""
    if selected is None:
        return False
    return answer_keys(selected) == answer_keys(question["correct_answer"])


def percent(correct: int, answered: int) -> float:
    if answered == 0:
        return 0.0
    value = Decimal(100 * correct) / Decimal(answered)
    return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))


# --------------------------------------------------------------------------
# Shaping rows for the API
# --------------------------------------------------------------------------


def _public_question(row: dict[str, Any]) -> dict[str, Any]:
    """A question as the learner sees it before answering: no correct answer, no explanation."""
    return {
        "id": row["id"],
        "type": row["type"],
        "stem": row["stem"],
        "options": row["options"] or [],
        "exam_domain_id": row["exam_domain_id"],
        "exam_domain_name": row["exam_domain_name"],
        "difficulty": row["difficulty"],
    }


def _question_result(row: dict[str, Any], selected: dict[str, Any] | None, correct: bool) -> dict[str, Any]:
    return {
        "question_id": row["id"],
        "type": row["type"],
        "stem": row["stem"],
        "options": row["options"] or [],
        "exam_domain_id": row["exam_domain_id"],
        "exam_domain_name": row["exam_domain_name"],
        "selected_answer": selected,
        "correct_answer": row["correct_answer"],
        "is_correct": correct,
        "explanation": row["explanation"],
    }


def _summary(row: dict[str, Any]) -> dict[str, Any]:
    return {
        **row,
        "score": None if row["score"] is None else float(row["score"]),
        "answered": int(row["answered"]),
        "correct": int(row["correct"]),
    }


def _domain_scores(results: list[dict[str, Any]], mastery: dict[int, float]) -> list[dict[str, Any]]:
    by_domain: dict[int, dict[str, Any]] = {}
    counts: dict[int, list[int]] = defaultdict(lambda: [0, 0])
    for r in results:
        domain_id = r["exam_domain_id"]
        if domain_id is None:
            continue
        by_domain.setdefault(domain_id, {"exam_domain_id": domain_id, "name": r["exam_domain_name"] or ""})
        counts[domain_id][1] += 1
        if r["is_correct"]:
            counts[domain_id][0] += 1
    return [
        {
            **by_domain[d],
            "correct": counts[d][0],
            "answered": counts[d][1],
            "mastery_score": mastery.get(d, percent(*counts[d])),
        }
        for d in sorted(by_domain, key=lambda d: (by_domain[d]["name"], d))
    ]


# --------------------------------------------------------------------------
# Use cases
# --------------------------------------------------------------------------


async def _require_certification(db: AsyncSession, certification_id: int) -> dict[str, Any]:
    certification = await repo.get_active_certification(db, certification_id)
    if certification is None:
        raise _unprocessable("That certification does not exist or is not open")
    return certification


async def list_topics(db: AsyncSession, certification_id: int) -> list[dict[str, Any]]:
    await _require_certification(db, certification_id)
    rows = await repo.list_topics(db, certification_id)
    return [{**r, "question_count": int(r["question_count"])} for r in rows]


async def start_quiz(db: AsyncSession, user_id: int, body: QuizStart) -> dict[str, Any]:
    certification = await _require_certification(db, body.certification_id)

    if body.exam_domain_id is not None:
        domain = await repo.get_domain(db, body.exam_domain_id)
        if domain is None or domain["certification_id"] != body.certification_id:
            raise _unprocessable("That topic does not belong to this certification")

    questions = await repo.pick_questions(db, body.certification_id, body.exam_domain_id, body.question_count)
    if not questions:
        raise _unprocessable("There are no practice questions for this selection yet")

    assessment = await repo.insert_assessment(
        db, user_id=user_id, certification_id=body.certification_id, type_=body.type
    )
    await db.commit()

    return {
        "assessment_id": assessment["id"],
        "certification_id": certification["id"],
        "certification_name": certification["name"],
        "type": body.type,
        "started_at": assessment["started_at"],
        "questions": [_public_question(q) for q in questions],
    }


async def submit_quiz(db: AsyncSession, user_id: int, assessment_id: int, body: QuizSubmit) -> dict[str, Any]:
    try:
        # Row lock: a double-click or a retry cannot grade the same quiz twice.
        assessment = await repo.get_assessment_for_user(db, assessment_id, user_id, for_update=True)
        if assessment is None:
            raise _not_found()
        if assessment["completed_at"] is not None:
            raise HTTPException(status.HTTP_409_CONFLICT, "This quiz was already submitted")

        ids = [a.question_id for a in body.answers]
        questions = {q["id"]: q for q in await repo.get_questions(db, assessment["certification_id"], ids)}
        missing = [i for i in ids if i not in questions]
        if missing:
            raise _unprocessable(f"Question {missing[0]} is not part of this certification's practice set")

        attempts: list[dict[str, Any]] = []
        for submitted in body.answers:
            question = questions[submitted.question_id]
            selected = validate_answer(question, submitted.selected_answer)
            attempts.append(
                {
                    "assessment_id": assessment_id,
                    "user_id": user_id,
                    "question_id": question["id"],
                    "selected_answer": selected,
                    "is_correct": is_correct(question, selected),
                    "time_spent_seconds": submitted.time_spent_seconds,
                }
            )

        correct = sum(1 for a in attempts if a["is_correct"])
        await repo.insert_attempts(db, attempts)
        await repo.complete_assessment(db, assessment_id, percent(correct, len(attempts)))

        domain_ids = sorted({q["exam_domain_id"] for q in questions.values() if q["exam_domain_id"] is not None})
        await repo.refresh_progress(db, user_id, domain_ids)
        # One transaction for the whole turn: attempts, score and progress land together or not at all.
        await db.commit()
    except BaseException:
        await db.rollback()
        raise

    return await get_result(db, user_id, assessment_id)


async def get_result(db: AsyncSession, user_id: int, assessment_id: int) -> dict[str, Any]:
    summary = await repo.get_summary_for_user(db, assessment_id, user_id)
    if summary is None:
        raise _not_found()

    rows = await repo.list_attempt_details(db, assessment_id)
    results = [_question_result(r, r["selected_answer"], bool(r["is_correct"])) for r in rows]
    domain_ids = sorted({r["exam_domain_id"] for r in results if r["exam_domain_id"] is not None})
    mastery = await repo.get_progress(db, user_id, domain_ids)

    return {**_summary(summary), "questions": results, "domains": _domain_scores(results, mastery)}


async def list_history(db: AsyncSession, user_id: int) -> list[dict[str, Any]]:
    return [_summary(r) for r in await repo.list_summaries_for_user(db, user_id, MAX_HISTORY)]
