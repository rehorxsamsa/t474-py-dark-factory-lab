FROM gitea/act_runner:0.6.1 AS runner

FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /uvx /bin/
COPY --from=runner /usr/local/bin/act_runner /usr/local/bin/act_runner

RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_LINK_MODE=copy \
    UV_CACHE_DIR=/tmp/uv-cache \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOME=/home/ci

RUN useradd --uid 1000 --create-home --home-dir /home/ci ci \
    && mkdir /data && chown ci:ci /data

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project \
    && chown -R ci:ci /opt/venv \
    && rm -rf /tmp/uv-cache
COPY --chown=ci:ci . .

USER 1000:1000
ENTRYPOINT ["/bin/sh", "/app/entrypoint.sh"]
