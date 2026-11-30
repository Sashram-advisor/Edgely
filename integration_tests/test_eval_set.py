"""The tutor evaluation set (L10) is well-formed and its grading is correct.

No model or database is called: these tests check the set against the seed
file and the grader against hand-written responses. Running the evaluation
itself needs a live API; see services/ai_tutor/eval/run_eval.py.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SEED = ROOT / "backend" / "app" / "database" / "migrations" / "Dummy Data 001 to 006"

_spec = importlib.util.spec_from_file_location("run_eval", ROOT / "services" / "ai_tutor" / "eval" / "run_eval.py")
run_eval = importlib.util.module_from_spec(_spec)
sys.modules["run_eval"] = run_eval  # dataclasses look the module up while it loads
_spec.loader.exec_module(run_eval)  # type: ignore[union-attr]


def _seed_documents() -> set[tuple[int, str]]:
    """(certification_id, title) of every document row in the seed."""
    text = SEED.read_text(encoding="utf-8")
    rows = re.findall(r"\(\s*\d+\s*,\s*(\d+)\s*,\s*'((?:[^']|'')*)'\s*,\s*'[^']*'\s*,\s*'(?:ready|processing|pending|failed|uploaded)'", text)
    return {(int(cert), title.replace("''", "'")) for cert, title in rows}


def test_set_has_at_least_five_cited_questions_and_one_refusal() -> None:
    items = run_eval.load_items()
    assert sum(i.expect_citations for i in items) >= 5
    assert any(not i.expect_citations for i in items)


def test_expected_documents_exist_in_the_seed_for_that_certification() -> None:
    documents = _seed_documents()
    assert documents, "could not read documents from the seed file"
    for item in run_eval.load_items():
        for title in item.expected_documents:
            assert (item.certification_id, title) in documents, f"{item.id}: {title!r} not in seed"


ITEM = run_eval.EvalItem(
    id="x",
    certification_id=1,
    question="?",
    expect_citations=True,
    expected_documents=["Doc A"],
    must_mention=["Standard-IA"],
)


@pytest.mark.parametrize(
    ("response", "ok"),
    [
        ({"answer": "Use S3 standard-ia [S1].", "citations": [{"document_title": "Doc A"}]}, True),
        ({"answer": "Use S3 Standard-IA.", "citations": []}, False),
        ({"answer": "Use S3 Standard-IA [S1].", "citations": [{"document_title": "Doc B"}]}, False),
        ({"answer": "Use Glacier [S1].", "citations": [{"document_title": "Doc A"}]}, False),
        ({}, False),
    ],
)
def test_grade_cited_item(response: dict, ok: bool) -> None:
    assert (run_eval.grade(ITEM, response) == []) is ok


def test_grade_refusal_item() -> None:
    item = run_eval.EvalItem(id="y", certification_id=1, question="?", expect_citations=False)
    assert run_eval.grade(item, {"answer": "That is not in your material.", "citations": []}) == []
    assert run_eval.grade(item, {"answer": "Canberra [S1]", "citations": [{"document_title": "Doc A"}]}) != []
