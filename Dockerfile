# syntax=docker/dockerfile:1

# ---- builder: uv.lock 기준으로 가상환경 생성 ----
FROM python:3.14-slim AS builder

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/app/.venv

WORKDIR /app

COPY pyproject.toml uv.lock .python-version ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project

# ---- runtime: uv 없이 가상환경과 소스만 포함 ----
FROM python:3.14-slim AS runtime

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

# non-root 전용 사용자 (uid 10002 고정: 서버의 DB 비밀번호 사본 movi_ingestion_password_pyback 소유자와 일치)
RUN groupadd --system --gid 10002 movi \
 && useradd --system --uid 10002 --gid movi --no-create-home --shell /usr/sbin/nologin movi

WORKDIR /app

COPY --from=builder /app/.venv /app/.venv
COPY app ./app
# 마이그레이션은 기동 시 자동 실행하지 않는다. 별도 명령: alembic upgrade head
COPY alembic.ini ./
COPY migrations ./migrations

USER 10002:10002

EXPOSE 8000

CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
