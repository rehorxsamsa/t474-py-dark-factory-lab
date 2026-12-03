FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /uvx /bin/

# git: the write policy checks which files belonged to the original repository.
RUN apt-get update \
    && apt-get install -y --no-install-recommends git \
    && rm -rf /var/lib/apt/lists/*

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_CACHE_DIR=/tmp/uv-cache \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    HOME=/home/runner

# Same UID as agent-sandbox: both work on the shared working copies in /work.
RUN useradd --uid 1000 --create-home --home-dir /home/runner runner

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project \
    && chown -R runner:runner /opt/venv \
    && rm -rf /tmp/uv-cache

COPY --chown=runner:runner . .

USER 1000:1000

EXPOSE 8000
CMD ["uvicorn", "runner.app:create_default_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
