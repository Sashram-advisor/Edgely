"""Scoring rules for a seeded quiz. No database and no FastAPI."""

from __future__ import annotations

from app.services.quiz_service import expected_keys, is_correct


def test_single_key_matches_one_choice() -> None:
    answer = {"key": "B"}
    assert expected_keys(answer) == {"B"}
    assert is_correct(answer, ["B"])
    assert not is_correct(answer, ["A"])
    assert not is_correct(answer, ["A", "B"])


def test_multiple_response_matches_the_set() -> None:
    answer = {"keys": ["A", "C"]}
    assert is_correct(answer, ["C", "A"])
    assert not is_correct(answer, ["A"])
    assert not is_correct(answer, ["A", "B", "C"])


def test_true_false_uses_the_same_key_shape() -> None:
    assert is_correct({"key": "F"}, ["F"])
    assert not is_correct({"key": "F"}, ["T"])


def test_a_json_string_is_decoded() -> None:
    assert expected_keys('{"key": "D"}') == {"D"}
