"""URL routing."""

from django.contrib.auth import views as auth_views
from django.urls import URLPattern, URLResolver, path

from web import views
from web.api import api
from web.metrics_view import metrics_page

urlpatterns: list[URLPattern | URLResolver] = [
    path("", views.home, name="home"),
    path("tickets/new", views.ticket_new, name="ticket_new"),
    path("tickets/<int:ticket_id>/replay", views.ticket_replay, name="ticket_replay"),
    path("runs/<int:run_id>", views.run_detail, name="run_detail"),
    path("runs/<int:run_id>/merge", views.run_merge, name="run_merge"),
    path("metrics", metrics_page, name="metrics"),
    path("kill-switch", views.kill_switch, name="kill_switch"),
    path("kill-switch/release", views.release_kill_switch, name="release_kill_switch"),
    path(
        "login",
        auth_views.LoginView.as_view(
            template_name="web/login.html", redirect_authenticated_user=True
        ),
        name="login",
    ),
    path("logout", auth_views.LogoutView.as_view(), name="logout"),
    path("api/", api.urls),
]
