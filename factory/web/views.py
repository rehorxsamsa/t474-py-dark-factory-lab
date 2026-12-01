"""Server-rendered pages of the dashboard."""

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from web.models import Ticket


def home(request: HttpRequest) -> HttpResponse:
    tickets = Ticket.objects.all()[:20]
    return render(request, "web/home.html", {"tickets": tickets})
