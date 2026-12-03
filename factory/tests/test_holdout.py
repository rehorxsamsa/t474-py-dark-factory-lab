from pathlib import Path

import pytest

from core.holdout import (
    MISSING,
    UNVERIFIED_WARNING,
    ScenarioResult,
    compare_body,
    evaluate,
    json_path,
    matches,
)
from runners.validator import load_scenarios

HOLDOUT = Path("/holdout")


def result(sid: str, group: str, passed: bool, detail: str = "") -> ScenarioResult:
    return ScenarioResult(sid, group, sid, passed, detail)


def test_json_path() -> None:
    body = {"items": [{"quantity": 2}], "totals": {"total": 423.89}}

    assert json_path(body, "totals.total") == 423.89
    assert json_path(body, "items.0.quantity") == 2
    assert json_path(body, "items.length") == 1
    assert json_path([1, 2, 3], "length") == 3
    assert json_path(body, "totals.vat") is MISSING
    assert json_path(body, "items.5.quantity") is MISSING


def test_matches_is_strict_about_types_but_tolerant_to_float_noise() -> None:
    assert matches(108.3, 108.30000000000001)
    assert not matches(423.89, 423.88)
    assert not matches(423.89, "423.89")  # a Decimal serialised as a string breaks the API
    assert not matches(1, True)
    assert matches("Monitor", "Monitor")


def test_compare_body_lists_every_problem() -> None:
    problems = compare_body({"a": 1, "b.c": 2, "d": 3}, {"a": 1, "b": {"c": 5}})

    assert problems == ["b.c čekáno 2, vráceno 5", "d chybí (čekáno 3)"]


def test_fix_of_one_group_without_regression_passes() -> None:
    baseline = [
        result("r1", "regrese", True),
        result("s1", "sleva", False),
        result("q1", "kvantita", False),
    ]
    current = [
        result("r1", "regrese", True),
        result("s1", "sleva", True),
        result("q1", "kvantita", False),
    ]

    verdict = evaluate(baseline, current)

    assert verdict.passed
    assert "opravené skupiny: sleva" in verdict.summary
    assert verdict.feedback == ""
    assert UNVERIFIED_WARNING not in verdict.summary


def test_fix_without_any_improved_group_passes_but_is_flagged() -> None:
    """Bug 7 has no scenario (D60): its fix must pass, but the human must see it (D106)."""
    baseline = [result("r1", "regrese", True), result("s1", "sleva", False)]

    verdict = evaluate(baseline, baseline)

    assert verdict.passed
    assert "opravené skupiny: žádná" in verdict.summary
    assert UNVERIFIED_WARNING in verdict.summary


def test_regression_fails() -> None:
    baseline = [result("r1", "regrese", True), result("s1", "sleva", False)]
    current = [
        result("r1", "regrese", False, "status čekán 201, vrácen 500"),
        result("s1", "sleva", True),
    ]

    verdict = evaluate(baseline, current)

    assert not verdict.passed
    assert "Regrese" in verdict.feedback and "vrácen 500" in verdict.feedback


def test_half_done_fix_of_a_group_fails() -> None:
    baseline = [result("z1", "zaokrouhleni", False), result("z2", "zaokrouhleni", False)]
    current = [
        result("z1", "zaokrouhleni", True),
        result("z2", "zaokrouhleni", False, "totals.total čekáno 423.89, vráceno '423.89'"),
    ]

    verdict = evaluate(baseline, current)

    assert not verdict.passed
    assert "Neúplná oprava" in verdict.feedback and "'423.89'" in verdict.feedback
    assert "✗ [zaokrouhleni] z2 (původně ✗)" in verdict.report


def test_holdout_files_are_valid_and_hidden_bugs_are_covered() -> None:
    scenarios = load_scenarios(HOLDOUT)

    groups = {s.group for s in scenarios}
    assert len(scenarios) >= 20
    assert {"regrese", "sleva", "kvantita", "zaokrouhleni"} <= groups
    assert all(step.path.startswith("/") for s in scenarios for step in s.steps)


def test_duplicate_scenario_ids_are_rejected(tmp_path: Path) -> None:
    entry = "- {id: a, group: g, title: t, steps: [{method: GET, path: /}]}\n"
    (tmp_path / "one.yaml").write_text(entry)
    (tmp_path / "two.yaml").write_text(entry)

    with pytest.raises(ValueError, match="Duplicitní"):
        load_scenarios(tmp_path)
