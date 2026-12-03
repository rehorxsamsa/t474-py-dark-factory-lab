"""Django settings – every deployment-specific value comes from the environment."""

import os
from decimal import Decimal
from pathlib import Path

import django_stubs_ext

from config.env import env_bool, env_decimal, env_int, env_str, require_env
from core.limits import RunLimits

# Lets generic Django classes (e.g. ModelForm[Ticket]) be subscripted at runtime.
django_stubs_ext.monkeypatch()

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = require_env("DJANGO_SECRET_KEY")
DEBUG = env_bool("DJANGO_DEBUG", default=False)
ALLOWED_HOSTS = [
    host.strip() for host in os.environ.get("DJANGO_ALLOWED_HOSTS", "").split(",") if host.strip()
]

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.staticfiles",
    "web",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "web.middleware.ApiOriginMiddleware",
    "web.middleware.FactoryLoginMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

# Optional login for shared use (D103). Off = local lab without login, as before.
FACTORY_AUTH = env_bool("FACTORY_AUTH", default=False)
# Bearer token for API clients when FACTORY_AUTH is on; empty = API only with a session.
FACTORY_API_TOKEN = env_str("FACTORY_API_TOKEN", "")
LOGIN_URL = "/login"
LOGIN_REDIRECT_URL = "/"
LOGOUT_REDIRECT_URL = "/login"

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "web.context.factory_state",
            ],
        },
    },
]

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "HOST": require_env("POSTGRES_HOST"),
        "PORT": os.environ.get("POSTGRES_PORT", "5432"),
        "NAME": require_env("POSTGRES_DB"),
        "USER": require_env("POSTGRES_USER"),
        "PASSWORD": require_env("POSTGRES_PASSWORD"),
    }
}

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

LANGUAGE_CODE = "cs"
TIME_ZONE = "Europe/Prague"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
# WhiteNoise serves the vendored libraries (web/static/vendor) straight from the app
# directories under Gunicorn, so there is no collectstatic step.
WHITENOISE_USE_FINDERS = True
WHITENOISE_AUTOREFRESH = DEBUG

REDIS_URL = require_env("REDIS_URL")

CELERY_BROKER_URL = REDIS_URL
CELERY_RESULT_BACKEND = REDIS_URL
CELERY_TASK_ALWAYS_EAGER = env_bool("CELERY_TASK_ALWAYS_EAGER", default=False)

# --- Factory ---
# Agent runner: fake (scripted, no model) | api (variant A, M3) | sdk (variant B, M4)
# | replay (answers from a recording, M7)
AGENT_RUNNER = env_str("AGENT_RUNNER", "fake")
# Git hosting: fake (in memory) | gitea (M5)
GIT_HOSTING = env_str("GIT_HOSTING", "fake")
FACTORY_PUBLIC_URL = env_str("FACTORY_PUBLIC_URL", "http://localhost:8080").rstrip("/")

RUN_LIMITS = RunLimits(
    max_attempts_per_step=env_int("RUN_MAX_ATTEMPTS", 3),
    max_review_rounds=env_int("RUN_MAX_REVIEW_ROUNDS", 3),
    max_tokens=env_int("RUN_MAX_TOKENS", 500_000),
    max_seconds=env_int("RUN_MAX_SECONDS", 1800),
    max_cost_usd=env_decimal("RUN_MAX_COST_USD", Decimal("5.00")),
)

# --- Variant A: own loop over the Messages API (AGENT_RUNNER=api) ---
# Read only here and in web/container.py; never logged, never put into a prompt.
ANTHROPIC_API_KEY = os.environ.get("ANTHROPIC_API_KEY", "").strip()
ANTHROPIC_MODEL = env_str("ANTHROPIC_MODEL", "claude-opus-5-5")
ANTHROPIC_EFFORT = env_str("ANTHROPIC_EFFORT", "medium")
# Per-role overrides, e.g. ANTHROPIC_MODEL_TRIAGE=claude-haiku-5-5 (empty = the defaults above).
MODEL_ROLES = ("triage", "reproducer", "programmer", "reviewer")
ROLE_MODELS = {role: env_str(f"ANTHROPIC_MODEL_{role.upper()}", "") for role in MODEL_ROLES}
ROLE_EFFORTS = {role: env_str(f"ANTHROPIC_EFFORT_{role.upper()}", "") for role in MODEL_ROLES}
ANTHROPIC_FALLBACKS = env_bool("ANTHROPIC_FALLBACKS", default=True)
AGENT_MAX_TURNS = env_int("AGENT_MAX_TURNS", 30)
SANDBOX_URL = env_str("SANDBOX_URL", "http://agent-sandbox:8000")
PROMPTS_DIR = env_str("PROMPTS_DIR", "/prompts")

# --- Variant B: Claude Agent SDK in agent-runner (AGENT_RUNNER=sdk) ---
AGENT_RUNNER_URL = env_str("AGENT_RUNNER_URL", "http://agent-runner:8000")

# --- Replay: agents answer from recordings in RECORDINGS_DIR (AGENT_RUNNER=replay) ---
RECORDINGS_DIR = env_str("RECORDINGS_DIR", str(BASE_DIR / "recordings"))
# pause after each recorded agent call, so that people can follow the demo
REPLAY_STEP_SECONDS = float(env_decimal("REPLAY_STEP_SECONDS", Decimal("2")))

# --- Validator: hidden holdout scenarios against staging (variants A and B) ---
HOLDOUT_DIR = env_str("HOLDOUT_DIR", "/holdout")
STAGING_URL = env_str("STAGING_URL", "http://staging:9000")
STAGING_SHOP_URL = env_str("STAGING_SHOP_URL", "http://staging:8000")
# Concurrent validations; slot n serves the shop on the port of STAGING_SHOP_URL + n.
STAGING_SLOTS = env_int("STAGING_SLOTS", 1)

# --- Integrator: pull requests in Gitea (GIT_HOSTING=gitea) ---
GITEA_URL = env_str("GITEA_URL", "http://gitea:3000")
GITEA_PUBLIC_URL = env_str("GITEA_PUBLIC_URL", "http://localhost:3000")  # links in the dashboard
GITEA_USER = env_str("GITEA_USER", "factory")
GITEA_PASSWORD = os.environ.get("GITEA_PASSWORD", "")
GITEA_REPO = env_str("GITEA_REPO", f"{GITEA_USER}/target-shop")
GITEA_BOT_TOKEN_FILE = env_str("GITEA_BOT_TOKEN_FILE", "/secrets/gitea-bot-token")
