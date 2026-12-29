FROM python:3.12-slim-trixie AS builder

COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /uvx /bin/

WORKDIR /app

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=0

COPY . .

RUN uv sync --locked --no-dev --no-editable --package mccarthy-backend

FROM builder AS integration-test

RUN uv sync --locked --no-editable --group dev

ENV PATH="/opt/venv/bin:${PATH}" \
    UV_CACHE_DIR=/tmp/uv-cache \
    PYTHONDONTWRITEBYTECODE=1

FROM python:3.12-slim-trixie AS runtime

ENV PATH="/opt/venv/bin:${PATH}" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

RUN apt-get update \
    && apt-get install --yes --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --system --gid 10001 mccarthy \
    && useradd --system --uid 10001 --gid mccarthy --create-home --home-dir /home/mccarthy mccarthy \
    && mkdir -p /app/backend/migrations /app/storage \
    && chown -R mccarthy:mccarthy /app

COPY --from=builder --chown=mccarthy:mccarthy /opt/venv /opt/venv
COPY --chown=mccarthy:mccarthy backend/migrations/ /app/backend/migrations/

USER mccarthy

EXPOSE 8000

CMD ["uvicorn", "mccarthy_api.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
