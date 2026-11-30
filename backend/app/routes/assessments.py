"""Assessment routes (checklist F2): submit a quiz, see its result, list past quizzes.

An assessment that belongs to someone else answers 404, the same as one that
does not exist. Register with app.include_router(router).
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Path
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.db import get_db
from app.core.dependencies import current_user_id
from app.schemas.quiz import AssessmentResult, AssessmentSummary, QuizSubmit
from app.services import quiz_service

router = APIRouter(prefix="/assessments", tags=["assessments"])

_AUTH_ERRORS = {
    401: {"description": "Missing or invalid access token"},
    403: {"description": "Valid token, but no platform user yet: call POST /users/me first"},
}


@router.get("/me", response_model=list[AssessmentSummary], responses=_AUTH_ERRORS)
async def my_assessments(
    user_id: int = Depends(current_user_id),
    db: AsyncSession = Depends(get_db),
) -> list[dict]:
    """The learner's most recent quizzes (up to 50), newest first, including unfinished ones."""
    return await quiz_service.list_history(db, user_id)


@router.get(
    "/{assessment_id}",
    response_model=AssessmentResult,
    responses={**_AUTH_ERRORS, 404: {"description": "No assessment with this id belongs to you"}},
)
async def get_assessment(
    assessment_id: int = Path(gt=0),
    user_id: int = Depends(current_user_id),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """One quiz with every answer, the correct answers and explanations, and per-topic scores."""
    return await quiz_service.get_result(db, user_id, assessment_id)


@router.post(
    "/{assessment_id}/submit",
    response_model=AssessmentResult,
    responses={
        **_AUTH_ERRORS,
        404: {"description": "No assessment with this id belongs to you"},
        409: {"description": "This quiz was already submitted"},
        422: {"description": "A question outside the certification, an unknown option, or the wrong answer shape"},
    },
)
async def submit_assessment(
    body: QuizSubmit,
    assessment_id: int = Path(gt=0),
    user_id: int = Depends(current_user_id),
    db: AsyncSession = Depends(get_db),
) -> dict:
    """Grade the quiz, record every attempt and update topic mastery, all in one transaction."""
    return await quiz_service.submit_quiz(db, user_id, assessment_id, body)
