"""Practice quiz API (checklist F2): start, submit, result and history.

* Route registration and authentication run everywhere.
* Everything else drives the real routes, service and SQL through TestClient
  against a disposable schema (conftest.py ``db_schema``), so it is skipped
  unless EDGELY_TEST_DATABASE_URL points at an empty Postgres database.
"""

from __future__ import annotations

import asyncio
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.db import get_db
from app.core.dependencies import current_user_id
from app.routes import assessments as assessments_routes
from app.routes import quiz as quiz_routes

USER = 7
OTHER_USER = 8


def _app() -> FastAPI:
    app = FastAPI()
    app.include_router(quiz_routes.router)
    app.include_router(assessments_routes.router)
    return app


# --------------------------------------------------------------------------
# Registration and authentication (no database)
# --------------------------------------------------------------------------


def test_routes_are_registered_on_the_real_app() -> None:
    from app.main import app

    paths = app.openapi()["paths"]
    assert "get" in paths["/quiz/topics"]
    assert "post" in paths["/quiz"]
    assert "get" in paths["/assessments/me"]
    assert "get" in paths["/assessments/{assessment_id}"]
    assert "post" in paths["/assessments/{assessment_id}/submit"]
    assert "409" in paths["/assessments/{assessment_id}/submit"]["post"]["responses"]


def test_questions_never_expose_answers_in_the_schema() -> None:
    schema = _app().openapi()["components"]["schemas"]["QuizQuestion"]["properties"]
    assert "correct_answer" not in schema
    assert "explanation" not in schema


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/quiz/topics?certification_id=1"),
        ("post", "/quiz"),
        ("get", "/assessments/me"),
        ("get", "/assessments/1"),
        ("post", "/assessments/1/submit"),
    ],
)
def test_no_token_is_401(method: str, path: str) -> None:
    response = TestClient(_app(), raise_server_exceptions=False).request(method.upper(), path, json={})
    assert response.status_code == 401


# --------------------------------------------------------------------------
# Real database
# --------------------------------------------------------------------------

SEED = """
INSERT INTO users (id, external_auth_id, display_name, email, role) VALUES
    (7, 'auth-7', 'Learner Seven', 'seven@example.com', 'learner'),
    (8, 'auth-8', 'Learner Eight', 'eight@example.com', 'learner');
INSERT INTO certifications (id, name, slug, description, is_active) VALUES
    (1, 'AWS Solutions Architect', 'aws-saa', NULL, true),
    (2, 'Google Cloud Architect', 'gcp-pca', NULL, true),
    (3, 'Retired Cert', 'retired', NULL, false);
INSERT INTO exam_domains (id, certification_id, parent_id, name, weight_percent) VALUES
    (10, 1, NULL, 'Security', 30),
    (11, 1, NULL, 'Storage', 30),
    (20, 2, NULL, 'Compute', 50);
INSERT INTO questions (id, certification_id, exam_domain_id, type, stem, options, correct_answer,
                       explanation, difficulty, generated_by, review_status) VALUES
    (1, 1, 10, 'multiple_choice', 'Q1', '[{"key":"A","text":"a"},{"key":"B","text":"b"}]', '{"key":"B"}',
        'Because B.', 'beginner', 'seed', 'approved'),
    (2, 1, 10, 'true_false', 'Q2', '[{"key":"T","text":"True"},{"key":"F","text":"False"}]', '{"key":"F"}',
        'False.', 'beginner', 'seed', 'approved'),
    (3, 1, 11, 'multiple_response', 'Q3',
        '[{"key":"A","text":"a"},{"key":"B","text":"b"},{"key":"C","text":"c"}]', '{"keys":["A","C"]}',
        'A and C.', 'intermediate', 'seed', 'approved'),
    (4, 1, 11, 'multiple_choice', 'Q4 pending', '[{"key":"A","text":"a"}]', '{"key":"A"}',
        NULL, NULL, 'seed', 'pending_review'),
    (5, 2, 20, 'multiple_choice', 'Q5 other cert', '[{"key":"A","text":"a"}]', '{"key":"A"}',
        NULL, NULL, 'seed', 'approved');
"""


@pytest.fixture
def api(test_database_url: str, db_schema: str, seed_sql) -> Iterator[TestClient]:
    """TestClient on the quiz routes, with get_db bound to the test schema.

    client.state["user_id"] switches the signed-in learner.
    """
    from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
    from sqlalchemy.pool import NullPool

    seed_sql(SEED)
    engine = create_async_engine(
        test_database_url.replace("postgresql://", "postgresql+asyncpg://", 1),
        poolclass=NullPool,
        connect_args={"server_settings": {"search_path": db_schema}},
    )

    async def test_db():
        async with AsyncSession(engine, expire_on_commit=False) as session:
            yield session

    app = _app()
    state = {"user_id": USER}
    app.dependency_overrides[get_db] = test_db
    app.dependency_overrides[current_user_id] = lambda: state["user_id"]
    client = TestClient(app)
    client.state = state
    client.sql = seed_sql
    try:
        yield client
    finally:
        asyncio.run(engine.dispose())


def _query(api: TestClient, sql: str) -> list[dict]:
    """Read rows back through the API's own session factory (test schema)."""
    from sqlalchemy import text

    async def go():
        get = api.app.dependency_overrides[get_db]
        async for session in get():
            result = await session.execute(text(sql))
            return [dict(r) for r in result.mappings().all()]

    return asyncio.run(go())


def _start(api: TestClient, **body) -> dict:
    response = api.post("/quiz", json={"certification_id": 1, **body})
    assert response.status_code == 201, response.text
    return response.json()


ALL_RIGHT = {1: {"key": "B"}, 2: {"key": "F"}, 3: {"keys": ["C", "A"]}}


def _answers(quiz: dict, chosen: dict[int, dict | None]) -> list[dict]:
    return [{"question_id": q["id"], "selected_answer": chosen.get(q["id"])} for q in quiz["questions"]]


def test_topics_list_only_domains_with_approved_questions(api: TestClient) -> None:
    response = api.get("/quiz/topics", params={"certification_id": 1})
    assert response.status_code == 200
    assert response.json() == [
        {"exam_domain_id": 10, "name": "Security", "question_count": 2},
        {"exam_domain_id": 11, "name": "Storage", "question_count": 1},
    ]
    assert api.get("/quiz/topics", params={"certification_id": 3}).status_code == 422


def test_start_serves_approved_questions_without_answers(api: TestClient) -> None:
    quiz = _start(api, question_count=10)
    assert quiz["certification_name"] == "AWS Solutions Architect"
    assert sorted(q["id"] for q in quiz["questions"]) == [1, 2, 3]  # not 4 (pending), not 5 (other cert)
    for q in quiz["questions"]:
        assert "correct_answer" not in q and "explanation" not in q
        assert q["options"]
    rows = _query(api, "SELECT user_id, certification_id, type, completed_at FROM assessments")
    assert rows == [{"user_id": USER, "certification_id": 1, "type": "concept_quiz", "completed_at": None}]


def test_start_by_topic_and_count(api: TestClient) -> None:
    quiz = _start(api, exam_domain_id=10, question_count=1)
    assert len(quiz["questions"]) == 1
    assert quiz["questions"][0]["exam_domain_id"] == 10


@pytest.mark.parametrize(
    "body",
    [
        {"certification_id": 3},  # inactive
        {"certification_id": 99},  # unknown
        {"certification_id": 1, "exam_domain_id": 20},  # topic of another certification
        {"certification_id": 2, "exam_domain_id": 20, "type": "concept_quiz", "question_count": 0},
    ],
)
def test_start_rejects_bad_selection(api: TestClient, body: dict) -> None:
    assert api.post("/quiz", json=body).status_code == 422


def test_submit_grades_records_and_updates_progress(api: TestClient) -> None:
    quiz = _start(api)
    response = api.post(
        f"/assessments/{quiz['assessment_id']}/submit",
        json={"answers": _answers(quiz, {1: {"key": "B"}, 2: {"key": "T"}, 3: {"keys": ["A", "C"]}})},
    )
    assert response.status_code == 200, response.text
    result = response.json()

    assert result["answered"] == 3 and result["correct"] == 2
    assert result["score"] == 66.67
    assert result["completed_at"] is not None
    by_id = {q["question_id"]: q for q in result["questions"]}
    assert by_id[2]["is_correct"] is False and by_id[2]["correct_answer"] == {"key": "F"}
    assert by_id[2]["explanation"] == "False."
    assert by_id[3]["selected_answer"] == {"keys": ["A", "C"]}
    assert {d["exam_domain_id"]: (d["correct"], d["answered"], d["mastery_score"]) for d in result["domains"]} == {
        10: (1, 2, 50.0),
        11: (1, 1, 100.0),
    }

    assert _query(api, "SELECT count(*) AS n FROM attempts")[0]["n"] == 3
    progress = _query(api, "SELECT exam_domain_id, mastery_score, questions_answered FROM progress ORDER BY 1")
    assert [(p["exam_domain_id"], float(p["mastery_score"]), p["questions_answered"]) for p in progress] == [
        (10, 50.0, 2),
        (11, 100.0, 1),
    ]


def test_progress_accumulates_across_quizzes(api: TestClient) -> None:
    first = _start(api)
    api.post(f"/assessments/{first['assessment_id']}/submit", json={"answers": _answers(first, {})})  # all skipped
    second = _start(api)
    api.post(f"/assessments/{second['assessment_id']}/submit", json={"answers": _answers(second, ALL_RIGHT)})

    progress = _query(api, "SELECT exam_domain_id, mastery_score, questions_answered FROM progress ORDER BY 1")
    assert [(p["exam_domain_id"], float(p["mastery_score"]), p["questions_answered"]) for p in progress] == [
        (10, 50.0, 4),
        (11, 50.0, 2),
    ]


def test_second_submit_is_409_and_changes_nothing(api: TestClient) -> None:
    quiz = _start(api)
    url = f"/assessments/{quiz['assessment_id']}/submit"
    assert api.post(url, json={"answers": _answers(quiz, ALL_RIGHT)}).status_code == 200
    assert api.post(url, json={"answers": _answers(quiz, {})}).status_code == 409
    assert _query(api, "SELECT count(*) AS n FROM attempts")[0]["n"] == 3
    assert float(_query(api, "SELECT score FROM assessments")[0]["score"]) == 100.0


@pytest.mark.parametrize(
    "answers",
    [
        [{"question_id": 4, "selected_answer": {"key": "A"}}],  # pending question
        [{"question_id": 5, "selected_answer": {"key": "A"}}],  # another certification's question
        [{"question_id": 1, "selected_answer": {"key": "Z"}}],  # unknown option
        [{"question_id": 3, "selected_answer": {"key": "A"}}],  # wrong shape for multiple_response
    ],
)
def test_invalid_submission_is_422_and_writes_nothing(api: TestClient, answers: list[dict]) -> None:
    quiz = _start(api)
    response = api.post(f"/assessments/{quiz['assessment_id']}/submit", json={"answers": answers})
    assert response.status_code == 422
    assert _query(api, "SELECT count(*) AS n FROM attempts")[0]["n"] == 0
    assert _query(api, "SELECT completed_at FROM assessments")[0]["completed_at"] is None
    assert _query(api, "SELECT count(*) AS n FROM progress")[0]["n"] == 0


def test_someone_elses_assessment_is_404(api: TestClient) -> None:
    quiz = _start(api)
    api.state["user_id"] = OTHER_USER
    assert api.get(f"/assessments/{quiz['assessment_id']}").status_code == 404
    response = api.post(f"/assessments/{quiz['assessment_id']}/submit", json={"answers": _answers(quiz, ALL_RIGHT)})
    assert response.status_code == 404
    assert api.get("/assessments/me").json() == []


def test_result_and_history(api: TestClient) -> None:
    first = _start(api)
    api.post(f"/assessments/{first['assessment_id']}/submit", json={"answers": _answers(first, ALL_RIGHT)})
    second = _start(api)  # left unfinished

    history = api.get("/assessments/me").json()
    assert [h["id"] for h in history] == [second["assessment_id"], first["assessment_id"]]
    assert history[0]["completed_at"] is None and history[0]["score"] is None and history[0]["answered"] == 0
    assert history[1]["score"] == 100.0 and history[1]["correct"] == 3

    replay = api.get(f"/assessments/{first['assessment_id']}").json()
    assert replay["score"] == 100.0
    assert all(q["is_correct"] for q in replay["questions"])
    assert all(q["correct_answer"] for q in replay["questions"])
