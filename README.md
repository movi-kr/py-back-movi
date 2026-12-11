# py-back-movi

MOVI 중고차 통합검색·AI 분석 플랫폼의 Python 백엔드입니다.

메인 백엔드는 Spring Boot이며, 이 서비스는 **데이터 수집**과 향후 **Python 기반 AI 분석**을 담당합니다.

> PostgreSQL은 MOVI 서버의 `movi-postgres`를 Spring Boot와 공유하며, 전용 계정 `movi_ingestion`으로 접속합니다. 로컬·CI에서는 `compose.local.yaml`로 같은 구성의 임시 DB를 띄웁니다.

## 기술 스택

| 구분 | 사용 기술 |
| --- | --- |
| 언어 | Python 3.14 |
| 웹 프레임워크 | FastAPI, Uvicorn |
| 설정 | Pydantic v2, pydantic-settings |
| DB | SQLAlchemy 2.x, psycopg 3, Alembic |
| 패키지 관리 | uv |
| 테스트 | pytest |
| Lint / Format | Ruff |
| 컨테이너 / DB | Docker Compose, PostgreSQL 18.7 (서버 공유) |

## 사전 준비

- [uv](https://docs.astral.sh/uv/) 설치
- Python 3.14 (없으면 `uv python install 3.14`로 설치)
- Docker 및 Docker Compose **v2.24.4 이상** (컨테이너로 실행할 경우)
  - `compose.local.yaml`의 `!override`가 v2.24.4 이상을 요구합니다 ([Docker 문서](https://docs.docker.com/reference/compose-file/merge/#replace-value)). 버전 확인: `docker compose version`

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

## DB 구성

PostgreSQL은 MOVI 서버의 기존 `movi-postgres`(Compose 프로젝트 `movi`, `/opt/movi/compose`)를 Spring Boot와 **공유**하고, 계정과 스키마는 분리합니다.

| 계정 | 사용처 | `public` (Spring 소유) | `ingestion` (Python 소유) |
| --- | --- | --- | --- |
| `movi_app` | Spring Boot | 소유 (테이블 생성·변경·CRUD) | 읽기 전용 (이후 생성 테이블 포함) |
| `movi_ingestion` | FastAPI / Worker / Alembic | 접근 불가 | 소유 (테이블 생성·변경·CRUD), 기본 `search_path` |
| `postgres` | 관리자 | 앱에서 사용하지 않음 | |

- 계정·스키마·권한은 `docker/postgres/initdb/`의 스크립트로 생성합니다. 서버 `/opt/movi/config/postgres/initdb/`와 **같은 내용**을 유지합니다.
- `ingestion-role.psql`은 멱등이라 이미 초기화된 DB에도 다시 실행할 수 있습니다.
- 비밀번호는 저장소·이미지·환경변수·로그에 남기지 않습니다. Compose secret → `/run/secrets/movi_ingestion_password`로 주입합니다.

## Docker Compose로 실행하기

`api`와 `worker`는 같은 이미지(`movi/py-back:0.1.0`, non-root uid `10002`)를 사용하며 실행 명령만 다릅니다.
Worker는 `worker` profile로 분리되어 있어 기본 `up`에서는 실행되지 않습니다 (처리 로직은 #4에서 구현).

### 서버 (MOVI VM) — 공유 DB 사용

| 항목 | 값 |
| --- | --- |
| Compose 파일 | `compose.yaml` (프로젝트 `py-back-movi`) |
| 네트워크 | 외부 네트워크 `movi-backend` (DB 호스트명 `postgres:5432`), DB 포트는 호스트에 공개하지 않음 |
| DB 비밀번호 | `/opt/movi/secrets/movi_ingestion_password_pyback` (uid 10002, 0400) |
| API 포트 | `127.0.0.1:18000` |
| 컨테이너 보안 | 읽기 전용 루트 파일시스템, `cap_drop: ALL`, `no-new-privileges` |

DB 비밀번호 사본 (최초 1회, `movi_ingestion` 비밀번호 변경 시 다시 실행 후 `--force-recreate`):

```bash
sudo install -o 10002 -g 10002 -m 0400 \
  /opt/movi/secrets/movi_ingestion_password \
  /opt/movi/secrets/movi_ingestion_password_pyback
```

```bash
cp .env.example .env            # 비밀번호는 넣지 않음
docker compose build
docker compose up -d api
docker compose ps
curl http://127.0.0.1:18000/health/live

# Worker (profile)
docker compose --profile worker run --rm worker
```

### 로컬 · CI — 임시 PostgreSQL 포함

서버 DB 없이 실행합니다. `compose.local.yaml`이 서버와 같은 버전(`postgres:18.7-bookworm`)·같은 initdb 스크립트로 PostgreSQL을 띄웁니다.

```bash
cp .env.example .env
./scripts/init-local-secrets.sh   # ./secrets/* 비밀번호 파일 생성 (Git 제외)

docker compose -f compose.yaml -f compose.local.yaml up -d --build   # 변경된 소스로 이미지 재빌드
curl http://127.0.0.1:8000/health/live

# Worker (profile)
docker compose -f compose.yaml -f compose.local.yaml --profile worker run --rm worker

# 중지 (DB 데이터는 local-postgres-data 볼륨에 유지) / 데이터까지 삭제
docker compose -f compose.yaml -f compose.local.yaml down
docker compose -f compose.yaml -f compose.local.yaml down -v
```

| 서비스 | 호스트 포트 |
| --- | --- |
| `postgres` | `127.0.0.1:5432` |
| `api` | `127.0.0.1:8000` |

로컬 DB 접속:

```bash
docker compose -f compose.yaml -f compose.local.yaml exec -u postgres postgres psql -d movi
```

## DB 마이그레이션 (Alembic)

- 대상은 `ingestion` 스키마뿐입니다. Alembic 버전 테이블(`alembic_version`)도 `ingestion`에 있습니다.
  다른 스키마(Spring 소유 `public`)는 비교·변경 대상에서 제외되고, DB 권한으로도 막혀 있습니다.
- `ingestion` 스키마 자체는 DB 초기화 스크립트(`docker/postgres/initdb`)가 만듭니다. Alembic은 테이블만 관리합니다.
- **API/Worker 기동 시 자동으로 실행하지 않습니다.** 아래 명령으로 따로 실행합니다.

```bash
# 로컬 임시 DB
docker compose -f compose.yaml -f compose.local.yaml run --rm api alembic upgrade head
docker compose -f compose.yaml -f compose.local.yaml run --rm api alembic current

# 서버 공유 DB (movi_ingestion 계정, ingestion 스키마만 변경)
docker compose run --rm api alembic upgrade head
```

| 명령 | 설명 |
| --- | --- |
| `alembic upgrade head` | 최신 버전까지 적용 |
| `alembic downgrade -1` | 한 단계 되돌리기 |
| `alembic current` | 현재 적용 버전 |
| `alembic revision --autogenerate -m "<설명>"` | 모델 변경으로 새 마이그레이션 초안 생성 (반드시 검토 후 커밋) |
| `alembic check` | 모델과 DB가 다르면 실패 |
| `alembic upgrade head --sql` | 실행할 SQL만 출력 (DB 접속·비밀번호 불필요) |

### 테이블 (`ingestion` 스키마)

| 테이블 | 설명 |
| --- | --- |
| `data_sources` | 수집 출처와 수집 권한 메타데이터 (`source_type`: `MOCK` / `OFFICIAL_API` / `LICENSED`, 권한 근거, 만료일, 원천 데이터 저장 허용 여부) |
| `collection_jobs` | 수집 작업 (`PENDING` / `RUNNING` / `SUCCEEDED` / `FAILED`), 처리 건수, 오류 |
| `raw_listings` | 출처별 수집 매물. `source_id + external_id` 유니크. 공통 필드는 컬럼, 원천 데이터(`raw_payload`, JSONB)는 저장이 허용된 출처만 |

## 환경변수

| 이름 | 기본값 | 설명 |
| --- | --- | --- |
| `APP_NAME` | `py-back-movi` | 애플리케이션 이름 |
| `APP_ENV` | `local` | 실행 환경 (`local`, `dev`, `prod`, `test`) |
| `DEBUG` | `false` | FastAPI 디버그 모드 |
| `LOG_LEVEL` | `INFO` | 로그 레벨 (`DEBUG`, `INFO`, `WARNING`, `ERROR`, `CRITICAL`) |
| `MOVI_DB_HOST` | `postgres` | DB 호스트 |
| `MOVI_DB_PORT` | `5432` | DB 포트 |
| `MOVI_DB_NAME` | `movi` | DB 이름 |
| `MOVI_DB_USERNAME` | `movi_ingestion` | DB 계정 |
| `MOVI_DB_PASSWORD_FILE` | `/run/secrets/movi_ingestion_password` | DB 비밀번호 파일 경로 (Compose secret). 파일이 없으면 DB 미구성으로 기동 (`/health/ready` 503) |
| `API_HOST_PORT` | `18000` | 서버 실행 시 API 호스트 포트 |
| `LOCAL_API_HOST_PORT` | `8000` | 로컬 실행 시 API 호스트 포트 |
| `LOCAL_DB_HOST_PORT` | `5432` | 로컬 실행 시 PostgreSQL 호스트 포트 |

환경변수가 `.env` 파일보다 우선합니다.

## 테스트 및 코드 품질

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

DB 통합 테스트(`tests/integration`)는 `MOVI_DB_TEST=1`일 때만 실행되며, 이때 DB에 접속하지 못하면 건너뛰지 않고 실패합니다.
테스트가 `alembic upgrade head`를 실행하므로 **로컬·CI 임시 DB에서만** 실행하세요 (공유 서버 DB 금지).

```bash
docker compose -f compose.yaml -f compose.local.yaml up -d postgres

MOVI_DB_TEST=1 MOVI_DB_HOST=127.0.0.1 \
MOVI_DB_PASSWORD_FILE=./secrets/movi_ingestion_password \
uv run pytest
```

## 프로젝트 구조

```
app/
├── main.py          # FastAPI 엔트리포인트
├── worker.py        # Worker 엔트리포인트 (placeholder, #4에서 구현)
├── api/
│   └── health.py    # GET /health/live, /health/ready
├── core/
│   ├── config.py    # 환경변수 설정 (pydantic-settings, DB 비밀번호 파일)
│   └── logging.py   # 기본 로깅 설정
└── db/
    ├── base.py      # DeclarativeBase (ingestion 스키마 고정)
    ├── engine.py    # 엔진·연결 풀·세션
    └── models.py    # data_sources / collection_jobs / raw_listings
migrations/          # Alembic (env.py, versions/)
alembic.ini
tests/               # pytest 테스트 (integration/: DB 통합 테스트)
docker/postgres/initdb/  # DB 계정·스키마·권한 (서버 initdb와 동일)
scripts/init-local-secrets.sh  # 로컬 DB 비밀번호 파일 생성
Dockerfile           # api / worker 공용 이미지 (multi-stage, uid 10002)
compose.yaml         # 서버 실행 (공유 DB, movi-backend)
compose.local.yaml   # 로컬·CI 오버라이드 (임시 PostgreSQL)
```

## API

| 메서드 | 경로 | 설명 |
| --- | --- | --- |
| `GET` | `/health/live` | 프로세스 생존 확인 (항상 `200 {"status":"ok"}`) |
| `GET` | `/health/ready` | DB 연결 확인 (`SELECT 1`). 성공 `200 {"status":"ok"}`, 실패·미구성 `503 {"status":"unavailable"}` |
