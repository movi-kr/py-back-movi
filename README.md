# py-back-movi

MOVI 중고차 통합검색·AI 분석 플랫폼의 Python 백엔드입니다.

메인 백엔드는 Spring Boot이며, 이 서비스는 **데이터 수집**과 향후 **Python 기반 AI 분석**을 담당합니다.

> 현재 운영 서버와 운영 PostgreSQL은 아직 구축되지 않았습니다. 로컬 개발용 PostgreSQL은 Docker Compose로 실행합니다.

## 기술 스택

| 구분 | 사용 기술 |
| --- | --- |
| 언어 | Python 3.14 |
| 웹 프레임워크 | FastAPI, Uvicorn |
| 설정 | Pydantic v2, pydantic-settings |
| 패키지 관리 | uv |
| 테스트 | pytest |
| Lint / Format | Ruff |
| 로컬 개발환경 | Docker Compose, PostgreSQL 18 |

## 사전 준비

- [uv](https://docs.astral.sh/uv/) 설치
- Python 3.14 (없으면 `uv python install 3.14`로 설치)
- Docker 및 Docker Compose v2 (컨테이너로 실행할 경우)

## 시작하기

```bash
# 의존성 설치 (uv.lock 기준)
uv sync --frozen

# 환경변수 파일 생성
cp .env.example .env

# 개발 서버 실행
uv run uvicorn app.main:app --reload
```

서버 실행 후 확인:

```bash
curl http://127.0.0.1:8000/health/live
# {"status":"ok"}
```

API 문서: http://127.0.0.1:8000/docs

## Docker Compose로 실행하기

운영 서버나 외부 DB 없이 로컬에서 PostgreSQL과 FastAPI를 함께 실행합니다.

| 서비스 | 설명 | 호스트 포트 |
| --- | --- | --- |
| `postgres` | 개발용 로컬 PostgreSQL 18 (Healthcheck 포함) | `127.0.0.1:5432` |
| `api` | FastAPI 서버 | `127.0.0.1:8000` |
| `worker` | 수집 Worker (`worker` profile, #4에서 구현 예정) | - |

`api`와 `worker`는 같은 이미지(`py-back-movi:local`)를 사용하며 실행 명령만 다릅니다.
포트는 외부에 노출되지 않도록 `127.0.0.1`에만 바인딩합니다.

```bash
# 환경변수 파일 생성 (POSTGRES_PASSWORD 필수)
cp .env.example .env

# 설정 검증 및 이미지 빌드
docker compose config -q
docker compose build

# PostgreSQL 실행 → Healthcheck 통과 후 API 실행
docker compose up -d postgres
docker compose up -d api

# 상태 및 동작 확인
docker compose ps
curl http://127.0.0.1:8000/health/live

# 로그 확인
docker compose logs -f api

# 중지 (DB 데이터는 postgres-data 볼륨에 유지됨)
docker compose down

# DB 데이터까지 삭제
docker compose down -v
```

`docker compose up -d`만 실행하면 `postgres`와 `api`가 함께 실행됩니다.
Worker는 profile로 분리되어 있어 명시적으로 실행해야 합니다.

```bash
docker compose --profile worker run --rm worker
```

PostgreSQL 접속:

```bash
docker compose exec postgres psql -U movi -d movi
```

## 환경변수

| 이름 | 기본값 | 설명 |
| --- | --- | --- |
| `APP_NAME` | `py-back-movi` | 애플리케이션 이름 |
| `APP_ENV` | `local` | 실행 환경 (`local`, `dev`, `prod`, `test`) |
| `DEBUG` | `false` | FastAPI 디버그 모드 |
| `LOG_LEVEL` | `INFO` | 로그 레벨 (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`) |
| `POSTGRES_DB` | `movi` | 로컬 PostgreSQL DB 이름 (Docker Compose) |
| `POSTGRES_USER` | `movi` | 로컬 PostgreSQL 사용자 (Docker Compose) |
| `POSTGRES_PASSWORD` | (필수) | 로컬 PostgreSQL 비밀번호. 운영 비밀번호 사용 금지 |
| `POSTGRES_HOST_PORT` | `5432` | 호스트에 노출할 PostgreSQL 포트 |
| `API_HOST_PORT` | `8000` | 호스트에 노출할 API 포트 |

환경변수가 `.env` 파일보다 우선합니다.

## 테스트 및 코드 품질

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

## 프로젝트 구조

```
app/
├── main.py          # FastAPI 엔트리포인트
├── worker.py        # Worker 엔트리포인트 (placeholder, #4에서 구현)
├── api/
│   └── health.py    # GET /health/live
└── core/
    ├── config.py    # 환경변수 설정 (pydantic-settings)
    └── logging.py   # 기본 로깅 설정
tests/               # pytest 테스트
Dockerfile           # api / worker 공용 이미지 (multi-stage, non-root)
compose.yaml         # 로컬 개발환경 (postgres, api, worker)
```

## API

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| `GET` | `/health/live` | 프로세스 생존 확인 (항상 `200 {"status":"ok"}`) |
