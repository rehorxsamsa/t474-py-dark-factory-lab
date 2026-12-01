"""REST API (Django Ninja). Request and response bodies are Pydantic models."""

from django.http import HttpRequest
from ninja import NinjaAPI, Status

from web.health import build_health_service
from web.models import Ticket
from web.schemas import CheckOut, ErrorOut, HealthOut, TicketIn, TicketOut

api = NinjaAPI(title="Dark Factory Lab API", version="1")


@api.get("/health", response={200: HealthOut, 503: HealthOut})
def health(request: HttpRequest) -> Status[HealthOut]:
    report = build_health_service().run()
    body = HealthOut(
        ok=report.ok,
        checks=[CheckOut(name=r.name, ok=r.ok, detail=r.detail) for r in report.results],
    )
    return Status(200 if report.ok else 503, body)


@api.post("/tickets", response={201: TicketOut})
def create_ticket(request: HttpRequest, payload: TicketIn) -> Status[TicketOut]:
    ticket = Ticket.objects.create(**payload.model_dump())
    return Status(201, TicketOut.model_validate(ticket))


@api.get("/tickets", response=list[TicketOut])
def list_tickets(request: HttpRequest) -> list[TicketOut]:
    return [TicketOut.model_validate(ticket) for ticket in Ticket.objects.all()]


@api.get("/tickets/{ticket_id}", response={200: TicketOut, 404: ErrorOut})
def get_ticket(request: HttpRequest, ticket_id: int) -> Status[TicketOut] | Status[ErrorOut]:
    ticket = Ticket.objects.filter(pk=ticket_id).first()
    if ticket is None:
        return Status(404, ErrorOut(detail="Ticket nenalezen."))
    return Status(200, TicketOut.model_validate(ticket))
