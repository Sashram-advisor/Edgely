"""Tutor evaluation (checklist L10): ask the questions in questions.yaml and grade the answers.

It talks to a running Edgely API the same way the browser does (POST /tutor/chat
with a learner's Bearer token), so it measures the whole path: retrieval,
prompt, model and citation parsing.

Prerequisites
-------------
* The API runs with the tutor mounted (``uvicorn app.merged_main:app``) on a
  database with the seed (D1) and embeddings (D2) loaded.
* A learner access token. The learner must be enrolled in every certification
  the set uses, or pass ``--enroll`` to enroll it first (409 "already enrolled"
  is fine).

Usage
-----
    python services/ai_tutor/eval/run_eval.py --api http://localhost:8000 --token "$TOKEN" --enroll
    python services/ai_tutor/eval/run_eval.py ... --only nacl-stateless --json results.json

Exit code 0 when every item passes, 1 when any fails, 2 for a setup error.
Each question starts a new conversation, so items do not influence each other.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

QUESTIONS_FILE = Path(__file__).with_name("questions.yaml")


@dataclass
class EvalItem:
    id: str
    certification_id: int
    question: str
    expect_citations: bool
    expected_documents: list[str] = field(default_factory=list)
    must_mention: list[str] = field(default_factory=list)


@dataclass
class Outcome:
    id: str
    passed: bool
    problems: list[str]
    cited_documents: list[str]
    seconds: float
    answer: str


def load_items(path: Path = QUESTIONS_FILE) -> list[EvalItem]:
    import yaml  # pyyaml is in services/ai_tutor/requirements.txt

    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or []
    items = [EvalItem(**entry) for entry in raw]
    ids = [i.id for i in items]
    if len(ids) != len(set(ids)):
        raise ValueError("questions.yaml has duplicate ids")
    for item in items:
        if item.expect_citations and not item.expected_documents:
            raise ValueError(f"{item.id}: expect_citations needs expected_documents")
    return items


def grade(item: EvalItem, response: dict[str, Any]) -> list[str]:
    """Problems with one /tutor/chat response; an empty list means the item passed."""
    answer = response.get("answer") or ""
    citations = response.get("citations") or []
    cited = {c.get("document_title") for c in citations}

    if not item.expect_citations:
        return [f"expected no citations, got {sorted(map(str, cited))}"] if citations else []

    problems: list[str] = []
    if not citations:
        problems.append("no citations")
    elif not cited & set(item.expected_documents):
        problems.append(f"cited {sorted(map(str, cited))}, expected one of {item.expected_documents}")
    lowered = answer.lower()
    missing = [term for term in item.must_mention if term.lower() not in lowered]
    if missing:
        problems.append(f"answer does not mention {missing}")
    return problems


# --------------------------------------------------------------------------
# HTTP
# --------------------------------------------------------------------------


class ApiError(Exception):
    def __init__(self, status: int, detail: str) -> None:
        super().__init__(f"HTTP {status}: {detail}")
        self.status = status


def _call(api: str, token: str, method: str, path: str, body: dict | None = None, timeout: float = 120) -> Any:
    request = urllib.request.Request(
        f"{api.rstrip('/')}{path}",
        method=method,
        data=None if body is None else json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.loads(response.read() or b"null")
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode(errors="replace")[:300]
        raise ApiError(exc.code, detail) from exc


def enroll(api: str, token: str, certification_ids: set[int]) -> None:
    _call(api, token, "POST", "/users/me")
    for cert_id in sorted(certification_ids):
        try:
            _call(api, token, "POST", "/enrollments", {"certification_id": cert_id})
        except ApiError as exc:
            if exc.status != 409:  # 409: already enrolled
                raise


def run(items: list[EvalItem], api: str, token: str) -> list[Outcome]:
    outcomes = []
    for item in items:
        started = time.monotonic()
        try:
            response = _call(
                api, token, "POST", "/tutor/chat",
                {"message": item.question, "certification_id": item.certification_id},
            )
            problems = grade(item, response)
        except (ApiError, urllib.error.URLError, TimeoutError) as exc:
            response, problems = {}, [f"request failed: {exc}"]
        outcomes.append(
            Outcome(
                id=item.id,
                passed=not problems,
                problems=problems,
                cited_documents=sorted({str(c.get("document_title")) for c in response.get("citations") or []}),
                seconds=round(time.monotonic() - started, 1),
                answer=response.get("answer") or "",
            )
        )
        mark = "PASS" if not problems else "FAIL"
        print(f"{mark}  {item.id:<28} {outcomes[-1].seconds:>5}s  {'; '.join(problems)}", flush=True)
    return outcomes


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--token", required=True, help="a learner's Supabase access token")
    parser.add_argument("--enroll", action="store_true", help="enroll the learner in every certification used")
    parser.add_argument("--only", action="append", help="run only this item id (repeatable)")
    parser.add_argument("--json", type=Path, help="also write every outcome, with full answers, to this file")
    args = parser.parse_args(argv)

    try:
        items = load_items()
        if args.only:
            unknown = set(args.only) - {i.id for i in items}
            if unknown:
                raise ValueError(f"unknown item ids: {sorted(unknown)}")
            items = [i for i in items if i.id in args.only]
        if args.enroll:
            enroll(args.api, args.token, {i.certification_id for i in items})
    except (ValueError, ApiError, urllib.error.URLError) as exc:
        print(f"setup failed: {exc}", file=sys.stderr)
        return 2

    outcomes = run(items, args.api, args.token)
    passed = sum(o.passed for o in outcomes)
    print(f"\n{passed}/{len(outcomes)} passed")
    if args.json:
        args.json.write_text(json.dumps([asdict(o) for o in outcomes], indent=2), encoding="utf-8")
    return 0 if passed == len(outcomes) else 1


if __name__ == "__main__":
    sys.exit(main())
