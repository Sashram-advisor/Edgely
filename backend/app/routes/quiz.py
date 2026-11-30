"""Practice quiz over the seeded, approved questions.

GET returns the questions without answers. POST scores them and stores the result.
Register with app.include_router(router).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.dependencies import current_user_id
from app.schemas.quiz import QuizQuestionOut, QuizResult, QuizSubmit
from app.services import quiz_service

router = APIRouter(prefix="/quiz", tags=["quiz"])

_AUTH_ERRORS = {
    401: {"description": "Missing or invalid access token"},
    403: {"description": "Valid token, but no platform user yet: call POST /users/me first"},
}


@router.get(
    "/questions",
    response_model=list[QuizQuestionOut],
    responses={
        **_AUTH_ERRORS,
        404: {"description": "This certification has no approved questions"},
    },
)
async def questions(
    certification_id: int = Query(gt=0),
    _user_id: int = Depends(current_user_id),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """Up to 10 approved questions. Correct answers are not included."""
    return await quiz_service.list_questions(db, certification_id)


@router.post(
    "/submissions",
    response_model=QuizResult,
    responses={
        **_AUTH_ERRORS,
        422: {"description": "A submitted question is not an approved question for this certification"},
    },
)
async def submit(
    body: QuizSubmit,
    user_id: int = Depends(current_user_id),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Score the answers, store the assessment, and return the percent plus explanations."""
    return await quiz_service.submit_quiz(db, user_id, body)
