FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /uvx /bin/

RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_CACHE_DIR=/tmp/uv-cache \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# The sandbox never runs as root; /work holds one git working copy per run.
RUN useradd --uid 1000 --create-home sandbox \
    && mkdir /work && chown sandbox:sandbox /work

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project \
    && chown -R sandbox:sandbox /opt/venv \
    && rm -rf /tmp/uv-cache

COPY --chown=sandbox:sandbox . .

USER 1000:1000

EXPOSE 8000
CMD ["uvicorn", "sandbox.app:create_default_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
