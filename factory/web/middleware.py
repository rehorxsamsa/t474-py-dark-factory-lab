"""Cross-site protection for the JSON API.

The API has no login (a local lab), so Django's cookie-based CSRF check does not
apply to it. Without this middleware any web page open in the browser could send
a "simple" cross-site POST to http://localhost:8080/api/runs/{id}/merge and bypass
the human gate, or start paid runs. Browsers always mark such requests with an
`Origin` (and `Sec-Fetch-Site`) header; command-line clients send neither, so
curl and scripts keep working.
"""

from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})
API_PREFIX = "/api/"


def is_cross_site(request: HttpRequest) -> bool:
    origin = request.headers.get("Origin")
    if origin is not None:
        own = f"{request.scheme}://{request.get_host()}"
        return origin != own and origin not in settings.CSRF_TRUSTED_ORIGINS
    return request.headers.get("Sec-Fetch-Site") == "cross-site"


class ApiOriginMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if (
            request.path.startswith(API_PREFIX)
            and request.method not in SAFE_METHODS
            and is_cross_site(request)
        ):
            return JsonResponse({"detail": "Požadavek z cizího webu API odmítá."}, status=403)
        return self.get_response(request)
