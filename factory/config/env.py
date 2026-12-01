"""Reading configuration from environment variables."""

import os
from collections.abc import Mapping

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
