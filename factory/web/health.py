"""Concrete health probes for the infrastructure used by Django."""

import redis
from django.conf import settings
from django.db import connection

from core.health import HealthCheck, HealthService


class DatabaseCheck:
    name = "database"

    def check(self) -> None:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")


class RedisCheck:
    name = "redis"

    def __init__(self, url: str) -> None:
        self._url = url

    def check(self) -> None:
        client = redis.Redis.from_url(self._url, socket_connect_timeout=2, socket_timeout=2)
        try:
            client.ping()
        finally:
            client.close()


def build_health_service() -> HealthService:
    checks: list[HealthCheck] = [DatabaseCheck(), RedisCheck(settings.REDIS_URL)]
    return HealthService(checks)
