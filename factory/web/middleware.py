"""Cross-site protection for the JSON API and the optional login (FACTORY_AUTH).

By default the API has no login (a local lab), so Django's cookie-based CSRF check does not
apply to it. Without this middleware any web page open in the browser could send
a "simple" cross-site POST to http://localhost:8080/api/runs/{id}/merge and bypass
the human gate, or start paid runs. Browsers always mark such requests with an
`Origin` (and `Sec-Fetch-Site`) header; command-line clients send neither, so
curl and scripts keep working.
"""

import hmac
from collections.abc import Callable

from django.conf import settings
from django.contrib.auth.views import redirect_to_login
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


PUBLIC_PREFIXES = ("/login", "/static/", "/api/health")


def has_valid_token(request: HttpRequest) -> bool:
    token: str = settings.FACTORY_API_TOKEN
    scheme, _, value = request.headers.get("Authorization", "").partition(" ")
    return bool(token) and scheme.lower() == "bearer" and hmac.compare_digest(value, token)


class FactoryLoginMiddleware:
    """With FACTORY_AUTH on, everything except login, static files and health needs a user.

    The dashboard redirects to the login page; the API answers 401 unless the request
    carries `Authorization: Bearer <FACTORY_API_TOKEN>` or a logged-in session.
    """

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        if (
            not settings.FACTORY_AUTH
            or request.path.startswith(PUBLIC_PREFIXES)
            or request.user.is_authenticated
        ):
            return self.get_response(request)
        if request.path.startswith(API_PREFIX):
            if has_valid_token(request):
                return self.get_response(request)
            return JsonResponse(
                {"detail": "Přihlas se, nebo pošli hlavičku Authorization: Bearer <token>."},
                status=401,
            )
        return redirect_to_login(request.get_full_path(), settings.LOGIN_URL)
