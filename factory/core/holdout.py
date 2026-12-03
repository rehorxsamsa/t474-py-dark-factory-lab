"""Holdout scenarios and the rule that decides whether a patched build passes them.

Scenarios are black-box HTTP checks the agents never see. They are run against
the original build and the patched build; a run passes when

* nothing that worked before breaks (no regression), and
* every group the patch improved now passes completely (no half-done fix).
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

MISSING = object()


class HoldoutStep(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    method: Literal["GET", "POST", "DELETE"]
    path: str
    json_body: dict[str, Any] | None = Field(default=None, alias="json")
    status: int | None = None
    expect: dict[str, Any] = Field(default_factory=dict)


class Scenario(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str
    group: str
    title: str
    steps: list[HoldoutStep] = Field(min_length=1)


@dataclass(frozen=True, slots=True)
class ScenarioResult:
    id: str
    group: str
    title: str
    passed: bool
    detail: str = ""


@dataclass(frozen=True, slots=True)
class Verdict:
    passed: bool
    summary: str
    feedback: str
    report: str


# A fix that improves no group passes (nothing regressed; bug 7 has no scenario, D60/D95),
# but the human at the gate must see that no hidden scenario confirmed it (D106).
UNVERIFIED_WARNING = (
    "⚠ Opravu neověřil žádný skrytý scénář – u lidské brány ji zkontroluj pečlivěji."
)


def json_path(data: Any, path: str) -> Any:
    """`totals.total`, `items.0.quantity`, `items.length`, `length`; MISSING if absent."""
    current = data
    for part in path.split("."):
        if part == "length" and isinstance(current, list | dict | str):
            current = len(current)
        elif isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        else:
            return MISSING
    return current


def matches(expected: Any, actual: Any) -> bool:
    """Numbers compare with a tolerance far below one haléř.

    Types must agree: 423.89 ≠ "423.89" (a Decimal serialised as a string breaks the API).
    """
    if isinstance(expected, bool) or isinstance(actual, bool):
        return expected is actual
    if isinstance(expected, int | float) and isinstance(actual, int | float):
        return abs(float(expected) - float(actual)) < 1e-6
    return bool(expected == actual)


def compare_body(expect: Mapping[str, Any], body: Any) -> list[str]:
    problems = []
    for path, expected in expect.items():
        actual = json_path(body, path)
        if actual is MISSING:
            problems.append(f"{path} chybí (čekáno {expected!r})")
        elif not matches(expected, actual):
            problems.append(f"{path} čekáno {expected!r}, vráceno {actual!r}")
    return problems


def evaluate(baseline: Sequence[ScenarioResult], current: Sequence[ScenarioResult]) -> Verdict:
    before = {result.id: result for result in baseline}
    regressions = [r for r in current if not r.passed and before[r.id].passed]
    improved = sorted({r.group for r in current if r.passed and not before[r.id].passed})
    incomplete = [r for r in current if r.group in improved and not r.passed]
    passed = not regressions and not incomplete

    def mark(passed: bool) -> str:
        return "✓" if passed else "✗"

    lines = [
        f"{mark(r.passed)} [{r.group}] {r.title} (původně {mark(before[r.id].passed)})"
        + (f" – {r.detail}" if r.detail else "")
        for r in current
    ]
    ok = sum(r.passed for r in current)
    summary = (
        f"Holdout: {ok}/{len(current)} scénářů prošlo; opravené skupiny: "
        f"{', '.join(improved) or 'žádná'}; regrese: {len(regressions)}, "
        f"neúplně opravené: {len(incomplete)}."
    )
    if passed and not improved:
        summary = f"{summary} {UNVERIFIED_WARNING}"
    problems = [
        *(
            f"Regrese – skrytý scénář „{r.title}“ dřív procházel, teď ne: {r.detail}"
            for r in regressions
        ),
        *(f"Neúplná oprava – skrytý scénář „{r.title}“ selhal: {r.detail}" for r in incomplete),
    ]
    return Verdict(passed, summary, "\n".join(problems), "\n".join(lines))
