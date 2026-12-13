FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS base
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
RUN --mount=type=secret,id=ca,target=/etc/ssl/certs/ca-certificates.crt pip install --no-cache-dir uv==0.13.9
COPY pyproject.toml uv.lock ./
RUN --mount=type=secret,id=ca,target=/etc/ssl/certs/ca-certificates.crt UV_SYSTEM_CERTS=true uv sync --frozen --no-dev --no-cache
COPY dip dip
COPY migrations migrations
COPY alembic.ini .
RUN chmod -R a+rX dip migrations alembic.ini

FROM base AS tests
RUN --mount=type=secret,id=ca,target=/etc/ssl/certs/ca-certificates.crt UV_SYSTEM_CERTS=true uv sync --frozen --no-cache
COPY tests tests

FROM base AS production
USER 10001
CMD ["sh", "-c", "exec uvicorn dip.main:app --host 0.0.0.0 --port ${PORT:-8000} --no-access-log --no-proxy-headers"]
