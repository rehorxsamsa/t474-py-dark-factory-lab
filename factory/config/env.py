"""Reading configuration from environment variables."""

import os
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

from django.core.exceptions import ImproperlyConfigured


def require_env(name: str, environ: Mapping[str, str] | None = None) -> str:
    """Return a non-empty environment variable or fail loudly."""
    source = os.environ if environ is None else environ
    value = source.get(name, "").strip()
    if not value:
        raise ImproperlyConfigured(f"Missing required environment variable {name}.")
    return value


def env_bool(name: str, default: bool, environ: Mapping[str, str] | None = None) -> bool:
    """Interpret an environment variable as a boolean flag."""
    source = os.environ if environ is None else environ
    value = source.get(name)
    if value is None or value.strip() == "":
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


def env_str(name: str, default: str, environ: Mapping[str, str] | None = None) -> str:
    """Return a stripped environment variable, or `default` when missing or blank."""
    source = os.environ if environ is None else environ
    value = source.get(name, "").strip()
    return value or default


def env_int(name: str, default: int, environ: Mapping[str, str] | None = None) -> int:
    raw = env_str(name, "", environ)
    if not raw:
        return default
    try:
        return int(raw)
    except ValueError as exc:
        raise ImproperlyConfigured(f"{name} must be an integer, got {raw!r}.") from exc


def env_decimal(name: str, default: Decimal, environ: Mapping[str, str] | None = None) -> Decimal:
    raw = env_str(name, "", environ)
    if not raw:
        return default
    try:
        return Decimal(raw)
    except InvalidOperation as exc:
        raise ImproperlyConfigured(f"{name} must be a decimal number, got {raw!r}.") from exc
