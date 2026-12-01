"""URL routing."""

from django.urls import URLPattern, URLResolver, path

from web import views
from web.api import api

urlpatterns: list[URLPattern | URLResolver] = [
    path("", views.home, name="home"),
    path("tickets/new", views.ticket_new, name="ticket_new"),
    path("tickets/<int:ticket_id>/replay", views.ticket_replay, name="ticket_replay"),
    path("runs/<int:run_id>", views.run_detail, name="run_detail"),
    path("runs/<int:run_id>/merge", views.run_merge, name="run_merge"),
    path("api/", api.urls),
]
