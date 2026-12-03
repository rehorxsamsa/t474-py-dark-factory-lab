"""Dashboard page with the metrics and the A/B comparison charts (Chart.js)."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from typing import Any

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from core.metrics import ALL, MEASURED_VARIANTS, Metrics
from core.run_machine import RunState
from web.metrics import (
    DEFAULT_PERIOD,
    PERIODS,
    VARIANT_LABELS,
    MetricsReport,
    UnknownPeriodError,
    metrics_report,
)

PERIOD_LABELS = {"7d": "7 dní", "30d": "30 dní", "all": "vše"}
COLUMNS = (*MEASURED_VARIANTS, ALL)

# How runs ended, in the order the outcome chart shows them.
OUTCOME_GROUPS: tuple[tuple[str, tuple[RunState, ...]], ...] = (
    ("Mergnuto", (RunState.MERGED,)),
    ("Čeká na merge", (RunState.PR_OPEN,)),
    ("Eskalace", (RunState.ESCALATED,)),
    ("Odmítnuto", (RunState.REJECTED,)),
    ("Rozpracováno", tuple(s for s in RunState if s.needs_agent)),
)


@dataclass(frozen=True, slots=True)
class Row:
    label: str
    help: str
    values: tuple[str, ...]


def percent(value: float | None) -> str:
    return "–" if value is None else f"{value * 100:.0f} %"


def usd(value: Decimal | None) -> str:
    return "–" if value is None else f"${value:.3f}"


def duration(value: timedelta | None) -> str:
    if value is None:
        return "–"
    minutes, seconds = divmod(round(value.total_seconds()), 60)
    return f"{minutes} min {seconds} s" if minutes else f"{seconds} s"


def number(value: float | int | None) -> str:
    if value is None:
        return "–"
    if isinstance(value, float):
        return f"{value:.1f}".replace(".", ",")
    return f"{value:,}".replace(",", " ")


ROWS: tuple[tuple[str, str, Callable[[Metrics], str]], ...] = (
    (
        "Autonomní úspěšnost",
        "dokončené běhy, které došly do PR bez eskalace",
        lambda m: percent(m.autonomous_success),
    ),
    ("Schválenost PR", "otevřené PR, které člověk mergnul", lambda m: percent(m.pr_approval)),
    ("Lead time", "průměr od startu běhu po otevření PR", lambda m: duration(m.lead_time)),
    (
        "Cena za mergnutý PR",
        "veškerá útrata varianty / mergnuté PR",
        lambda m: usd(m.cost_per_merge),
    ),
    ("Cena za otevřený PR", "veškerá útrata varianty / otevřené PR", lambda m: usd(m.cost_per_pr)),
    (
        "Tokeny na mergnutý PR",
        "veškeré tokeny varianty / mergnuté PR",
        lambda m: number(m.tokens_per_merge),
    ),
    (
        "Holdout pass rate",
        "běhy, které prošly skrytými scénáři na první pokus",
        lambda m: percent(m.holdout_pass_rate),
    ),
    ("Regrese", "mergnuté PR, po kterých neprošla CI na main", lambda m: number(m.regressions)),
    ("Kola review", "průměr vrácení od Recenzenta", lambda m: number(m.review_rounds)),
    ("Běhy", "dokončené / všechny", lambda m: f"{m.finished} / {m.runs}"),
    ("PR otevřené / mergnuté", "", lambda m: f"{m.pull_requests} / {m.merged}"),
    ("Eskalace / odmítnutí", "", lambda m: f"{m.escalated} / {m.rejected}"),
    (
        "Útrata celkem",
        "tokeny a cena v USD",
        lambda m: f"{usd(m.total_cost)} · {number(m.total_tokens)}",
    ),
)


ROLE_LABELS = {
    "triage": "Triage",
    "reproducer": "Reproduktor",
    "programmer": "Programátor",
    "reviewer": "Recenzent",
}


def metrics_page(request: HttpRequest) -> HttpResponse:
    period = request.GET.get("period", DEFAULT_PERIOD)
    try:
        report = metrics_report(period)
    except UnknownPeriodError:
        period = DEFAULT_PERIOD
        report = metrics_report(period)
    rows = [
        Row(label, help_text, tuple(fmt(report.metrics[c]) for c in COLUMNS))
        for label, help_text, fmt in ROWS
    ]
    context = {
        "period": period,
        "periods": [(key, PERIOD_LABELS[key]) for key in PERIODS],
        "columns": [VARIANT_LABELS[c] for c in COLUMNS],
        "rows": rows,
        "measured_runs": report.metrics[ALL].runs,
        "chart_data": chart_data(report),
        "role_models": [
            {
                "variant": VARIANT_LABELS.get(u.variant, u.variant),
                "role": ROLE_LABELS.get(u.role, u.role),
                "model": u.model or "neuvedeno (starší běh)",
                "calls": u.calls,
                "success": f"{100 * u.succeeded // u.calls} %" if u.calls else "–",
                "tokens": f"{u.tokens:,}".replace(",", " "),
                "avg_cost": f"${u.avg_cost_usd}",
                "cost": f"${u.cost_usd.quantize(Decimal('0.001'))}",
                "seconds": f"{u.avg_duration_ms / 1000:.0f} s",
            }
            for u in report.role_models
        ],
    }
    return render(request, "web/metrics.html", context)


def chart_data(report: MetricsReport) -> dict[str, Any]:
    """Plain numbers for Chart.js; every chart has variant A and B as its two series."""
    days = sorted({p.day for p in report.daily})
    cost_by_day = {(p.day, p.variant): float(p.cost_usd) for p in report.daily}

    def lead_minutes(m: Metrics) -> float | None:
        return round(m.lead_time.total_seconds() / 60, 2) if m.lead_time else None

    def cost(value: Decimal | None) -> float | None:
        return None if value is None else round(float(value), 4)

    return {
        "variants": [
            {
                "key": v,
                "label": VARIANT_LABELS[v],
                "outcomes": [
                    sum(report.outcomes[v][s] for s in states) for _, states in OUTCOME_GROUPS
                ],
                "cost_per_pr": cost(report.metrics[v].cost_per_pr),
                "cost_per_merge": cost(report.metrics[v].cost_per_merge),
                "lead_minutes": lead_minutes(report.metrics[v]),
                "daily_cost": [round(cost_by_day.get((d, v), 0.0), 4) for d in days],
            }
            for v in MEASURED_VARIANTS
        ],
        "outcome_labels": [label for label, _ in OUTCOME_GROUPS],
        "days": [d.strftime("%-d. %-m.") for d in days],
    }
