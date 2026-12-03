FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.13.12 /uv /uvx /bin/

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_CACHE_DIR=/tmp/uv-cache \
    PATH="/opt/venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

RUN useradd --uid 1000 --create-home egress

WORKDIR /app

# The proxy itself needs only the standard library; the dev tools are for the checks.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project \
    && chown -R egress:egress /opt/venv \
    && rm -rf /tmp/uv-cache

COPY --chown=egress:egress . .

USER 1000:1000

EXPOSE 3128
CMD ["python", "-m", "proxy.server"]
