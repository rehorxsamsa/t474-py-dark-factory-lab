"""REST API (Django Ninja). Request and response bodies are Pydantic models."""

from django.http import HttpRequest
from ninja import NinjaAPI, Status

from core.git_hosting import GitHostingError
from core.run_machine import InvalidTransitionError
from web import services
from web.health import build_health_service
from web.metrics import DEFAULT_PERIOD, UnknownPeriodError, metrics_report
from web.models import Run, Ticket
from web.schemas import (
    CheckOut,
    ErrorOut,
    HealthOut,
    KillSwitchOut,
    MetricsOut,
    RunDetailOut,
    RunOut,
    TicketIn,
    TicketOut,
    metrics_out,
    run_detail_out,
    run_out,
    ticket_out,
)

api = NinjaAPI(title="Dark Factory Lab API", version="1")

TICKET_NOT_FOUND = ErrorOut(detail="Ticket nenalezen.")
RUN_NOT_FOUND = ErrorOut(detail="Běh nenalezen.")
FACTORY_STOPPED = ErrorOut(detail="Továrna je zastavená (kill switch). Nejdřív ji uvolni.")


@api.get("/health", response={200: HealthOut, 503: HealthOut})
def health(request: HttpRequest) -> Status[HealthOut]:
    report = build_health_service().run()
    body = HealthOut(
        ok=report.ok,
        checks=[CheckOut(name=r.name, ok=r.ok, detail=r.detail) for r in report.results],
    )
    return Status(200 if report.ok else 503, body)


@api.post("/tickets", response={201: TicketOut, 409: ErrorOut})
def create_ticket(request: HttpRequest, payload: TicketIn) -> Status[TicketOut] | Status[ErrorOut]:
    try:
        ticket, _ = services.submit_ticket(services.TicketInput(**payload.model_dump()))
    except services.FactoryStoppedError:
        return Status(409, FACTORY_STOPPED)
    return Status(201, ticket_out(ticket))


@api.get("/tickets", response=list[TicketOut])
def list_tickets(request: HttpRequest) -> list[TicketOut]:
    return [ticket_out(ticket) for ticket in Ticket.objects.all()]


@api.get("/tickets/{ticket_id}", response={200: TicketOut, 404: ErrorOut})
def get_ticket(request: HttpRequest, ticket_id: int) -> Status[TicketOut] | Status[ErrorOut]:
    ticket = Ticket.objects.filter(pk=ticket_id).first()
    if ticket is None:
        return Status(404, TICKET_NOT_FOUND)
    return Status(200, ticket_out(ticket))


@api.post(
    "/tickets/{ticket_id}/runs", response={201: RunOut, 404: ErrorOut, 409: ErrorOut, 422: ErrorOut}
)
def replay_ticket(
    request: HttpRequest, ticket_id: int, runner: str | None = None
) -> Status[RunOut] | Status[ErrorOut]:
    """Replay a ticket; `?runner=api|sdk` picks the agent variant for an A/B comparison."""
    ticket = Ticket.objects.filter(pk=ticket_id).first()
    if ticket is None:
        return Status(404, TICKET_NOT_FOUND)
    try:
        snapshot = services.replay_ticket(ticket, runner)
    except services.UnknownRunnerError:
        return Status(422, ErrorOut(detail=f"Neznámá nebo nedostupná varianta: {runner}."))
    except services.FactoryStoppedError:
        return Status(409, FACTORY_STOPPED)
    except services.ActiveRunError:
        return Status(409, ErrorOut(detail="Ticket už má rozpracovaný běh."))
    return Status(201, run_out(Run.objects.select_related("ticket").get(pk=snapshot.id)))


@api.get("/runs", response=list[RunOut])
def list_runs(request: HttpRequest) -> list[RunOut]:
    return [run_out(run) for run in Run.objects.select_related("ticket")[:200]]


@api.get("/runs/{run_id}", response={200: RunDetailOut, 404: ErrorOut})
def get_run(request: HttpRequest, run_id: int) -> Status[RunDetailOut] | Status[ErrorOut]:
    run = Run.objects.select_related("ticket").filter(pk=run_id).first()
    if run is None:
        return Status(404, RUN_NOT_FOUND)
    return Status(200, run_detail_out(run))


@api.post(
    "/runs/{run_id}/merge", response={200: RunOut, 404: ErrorOut, 409: ErrorOut, 502: ErrorOut}
)
def merge_run(request: HttpRequest, run_id: int) -> Status[RunOut] | Status[ErrorOut]:
    if not Run.objects.filter(pk=run_id).exists():
        return Status(404, RUN_NOT_FOUND)
    try:
        services.approve_merge(run_id)
    except InvalidTransitionError:
        return Status(409, ErrorOut(detail="Mergnout jde jen běh s otevřeným PR (pr_open)."))
    except GitHostingError as exc:
        return Status(502, ErrorOut(detail=f"Git hosting selhal: {exc}"))
    return Status(200, run_out(Run.objects.select_related("ticket").get(pk=run_id)))


@api.get("/metrics", response={200: MetricsOut, 422: ErrorOut})
def metrics(
    request: HttpRequest, period: str = DEFAULT_PERIOD
) -> Status[MetricsOut] | Status[ErrorOut]:
    """Metrics of variants A and B (and both together) for `period`: 7d, 30d or all."""
    try:
        report = metrics_report(period)
    except UnknownPeriodError:
        return Status(422, ErrorOut(detail=f"Neznámé období: {period} (7d, 30d, all)."))
    return Status(200, metrics_out(report))


@api.get("/kill-switch", response=KillSwitchOut)
def kill_switch_state(request: HttpRequest) -> KillSwitchOut:
    return KillSwitchOut(stopped=services.factory_stopped())


@api.post("/kill-switch", response=KillSwitchOut)
def kill_switch(request: HttpRequest) -> KillSwitchOut:
    """Stop everything: empty the queue, terminate running steps, escalate working runs."""
    report = services.kill_switch()
    return KillSwitchOut(
        stopped=True,
        halted_runs=report.halted_runs,
        purged_tasks=report.purged_tasks,
        revoked_tasks=report.revoked_tasks,
    )


@api.post("/kill-switch/release", response=KillSwitchOut)
def release_kill_switch(request: HttpRequest) -> KillSwitchOut:
    services.release_kill_switch()
    return KillSwitchOut(stopped=False)
