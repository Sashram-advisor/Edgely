"""Practice quiz routes (checklist F2): pick a topic and start a quiz.

Grading and history live in routes/assessments.py. The learner always comes
from the login token (current_user_id), never the body.
Register with app.include_router(router).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.dependencies import current_user_id
from app.schemas.quiz import QuizOut, QuizStart, TopicOut
from app.services import quiz_service

router = APIRouter(prefix="/quiz", tags=["quiz"])

_AUTH_ERRORS = {
    401: {"description": "Missing or invalid access token"},
    403: {"description": "Valid token, but no platform user yet: call POST /users/me first"},
}


@router.get(
    "/topics",
    response_model=list[TopicOut],
    responses={**_AUTH_ERRORS, 422: {"description": "Unknown or inactive certification"}},
)
async def list_topics(
    certification_id: int = Query(gt=0),
    _user_id: int = Depends(current_user_id),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Exam domains of a certification that have approved practice questions, with counts."""
    return await quiz_service.list_topics(db, certification_id)


@router.post(
    "",
    response_model=QuizOut,
    status_code=status.HTTP_201_CREATED,
    responses={
        **_AUTH_ERRORS,
        422: {"description": "Unknown certification, topic from another certification, or no questions"},
    },
)
async def start_quiz(
    body: QuizStart,
    user_id: int = Depends(current_user_id),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Start a quiz: creates an assessment and returns its questions without the answers."""
    return await quiz_service.start_quiz(db, user_id, body)
