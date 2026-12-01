"""Template context shared by every dashboard page."""

from django.http import HttpRequest
from redis.exceptions import RedisError

from web import services


def factory_state(request: HttpRequest) -> dict[str, bool]:
    """Shows the kill switch banner on every page."""
    try:
        return {"factory_stopped": services.factory_stopped()}
    except RedisError:
        return {"factory_stopped": False}
