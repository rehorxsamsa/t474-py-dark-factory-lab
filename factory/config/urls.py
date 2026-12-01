"""URL routing."""

from django.urls import URLPattern, URLResolver, path

from web.api import api
from web.views import home

urlpatterns: list[URLPattern | URLResolver] = [
    path("", home, name="home"),
    path("api/", api.urls),
]
