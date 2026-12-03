FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /uvx /bin/

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_CACHE_DIR=/tmp/uv-cache \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN useradd --uid 1000 --create-home staging

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project \
    && chown -R staging:staging /opt/venv \
    && rm -rf /tmp/uv-cache

COPY --chown=staging:staging . .

USER 1000:1000

# 9000 = deployment controller, 8000 = the deployed shop (Gunicorn)
EXPOSE 8000 9000
CMD ["uvicorn", "stage.app:create_default_app", "--factory", "--host", "0.0.0.0", "--port", "9000"]
