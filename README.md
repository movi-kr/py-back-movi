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
| DB | SQLAlchemy 2.x (Core), psycopg 3. 테이블은 main-back Flyway가 관리 |
| 수집 | httpx2, selectolax |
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

| 계정 | 사용처 | `market` (앱 조회용) | `ingestion` (수집 과정용) | `public` |
| --- | --- | --- | --- | --- |
| `movi_owner` | main-back Flyway만 | 소유 (테이블 생성·변경) | 소유 (테이블 생성·변경) | USAGE |
| `movi_ingestion` | 이 저장소 (API, 수집기) | SELECT·INSERT·UPDATE, `listing_option`·`listing_photo`·`inspection_panel` DELETE | SELECT·INSERT·UPDATE, `listing_raw` DELETE. 기본 `search_path` | 접근 불가 |
| `movi_app` | main-back (Spring) | SELECT | `crawl_recheck` INSERT만 | USAGE |
| `postgres` | 관리자 | 앱에서 사용하지 않음 | | |

- **테이블은 main-back-movi의 Flyway 한 곳에서만 만들고 바꿉니다** (`src/main/resources/db/migration`). 이 저장소에는 마이그레이션이 없고, `app/db/tables.py`는 그 테이블을 읽고 쓰기 위한 매핑입니다. 컬럼을 바꿀 때는 main-back 마이그레이션을 먼저 바꾸고 `tables.py`를 맞춥니다.
- 테이블 권한은 Flyway `V3__grants.sql`이 부여합니다. 새 테이블을 추가하는 마이그레이션은 권한도 함께 부여해야 합니다.
- 계정과 스키마는 `docker/postgres/initdb/`의 스크립트로 만듭니다(10: `movi_app`, 20: `movi_ingestion`, 30: `movi_owner`와 두 스키마). 서버 `/opt/movi/config/postgres/initdb/`와 **같은 내용**을 유지합니다.
- `*.psql`은 멱등이라 이미 초기화된 DB에도 다시 실행할 수 있습니다.
- 비밀번호는 저장소·이미지·환경변수·로그에 남기지 않습니다. Compose secret → `/run/secrets/movi_ingestion_password`로 주입합니다.

## Docker Compose로 실행하기

`api`와 `worker`는 같은 이미지(`movi/py-back:0.1.0`, non-root uid `10002`)를 사용하며 실행 명령만 다릅니다.
Worker는 `worker` profile로 분리되어 있어 기본 `up`에서는 실행되지 않습니다. 수집기는 `worker` 서비스로 한 번씩 수동 실행합니다 (아래 "수집기").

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

# 수집기 수동 실행 (profile worker)
docker compose --profile worker run --rm --name movi-crawler worker \
  python -m app.crawler run --site kbchachacha --max-pages 2 --max-details 20
```

### 로컬 · CI — 임시 PostgreSQL 포함

서버 DB 없이 실행합니다. `compose.local.yaml`이 서버와 같은 버전(`postgres:18.7-bookworm`)·같은 initdb 스크립트로 PostgreSQL을 띄웁니다.
initdb는 계정과 스키마까지만 만듭니다. 테이블이 필요하면 main-back-movi의 Flyway SQL을 `movi_owner`로 적용합니다.

```bash
for f in ../main-back-movi/src/main/resources/db/migration/V*.sql; do
  docker compose -f compose.yaml -f compose.local.yaml exec -T -u postgres postgres \
    psql -v ON_ERROR_STOP=1 -d movi -U movi_owner < "$f"
done
```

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

## 수집기

`python -m app.crawler run --site <사이트> [--max-pages N] [--max-details N]`

| 옵션 | 기본값 | 설명 |
| --- | --- | --- |
| `--site` | (필수) | `kbchachacha` |
| `--max-pages` | 없음 (목록 끝까지) | 목록 최대 페이지. 지정하면 `partial` 실행이며 판매 종료를 판정하지 않음 |
| `--max-details` | 3000 | 상세 최대 건수 |

종료 코드는 `0`(success·partial), `1`(failed), `2`(DB 미구성)입니다. 로그는 stdout에 JSON 한 줄씩 남기며, 비밀번호·쿠키·요청 헤더는 출력하지 않습니다.

### 처리 순서

1. `ingestion.crawl_run`에 `running` 행을 만든다.
2. 목록: 페이지마다 카드를 파싱해 `market.listing`에 upsert하고, 카드 HTML은 `ingestion.listing_raw`(`LIST`)에 저장. 새 매물 키가 없는 페이지가 나오면 목록 끝.
3. 상세 대상: `detail_fetched_at`이 없거나 가격이 바뀐 매물을 오래된 순으로 `--max-details`만큼.
4. 상세: 옵션·사진·차량 상태를 하위 테이블에 통째로 교체, 상세 HTML은 `listing_raw`(`DETAIL`).
5. 판매 종료: 목록을 끝까지 돈 `success` 실행에서만. 연속 2회 안 보이면 `SOLD`, 다시 보이면 `ON_SALE`.
6. `crawl_run`에 건수와 상태(`success` / `partial` / `failed`)를 기록.

### 요청 규칙 (KB차차차)

| 항목 | 규칙 |
| --- | --- |
| 요청 경로 | 목록 `/public/search/list.empty?page=N`, 상세 `/public/car/detail.kbc?carSeq=N`만. robots.txt 금지 경로는 요청하지 않음 |
| 간격 | 1.5~3초 무작위, 동시 요청 1개 |
| 403·429·캡차 | 즉시 중단(`failed`), 우회하지 않음. 로그에 감지한 표시어와 페이지 제목을 남김 |
| 5xx·시간 초과 | 30초, 2분, 5분 간격으로 최대 3번 재시도 |
| 구조 변경 | 매물 키·차명·가격이 비거나 목록 건수가 직전 성공 실행보다 50% 넘게 줄면 `failed` |
| 요청 상한 | `--max-pages`를 주면 `max-pages + max-details`회를 넘는 요청은 보내지 않음 (재시도 포함) |

### 값 변환과 원본 저장

- 가격은 현금 판매가만(`만원 × 10,000`). 리스·승계·렌트 등 현금가가 분명하지 않거나 숫자가 아니면 `NULL` (0 금지).
- 연식은 연형(예: `22년형`)을 우선, 없으면 최초 등록 연도. 제조사는 상세 JSON-LD `brand`, 모델·트림은 차명에서 나눔(`app/crawler/normalize.py`의 `split_model`).
- 변속기·색상은 상세 HTML에 없어 `NULL` (제원정보 팝업은 요청하지 않음).
- 옵션은 `market.option_alias`(source=`kbchachacha`)로 매핑하고, 없는 이름은 `ingestion.unmapped_option`에 쌓는다.
- 사진은 URL만 저장한다.
- **딜러 이름·전화번호·주소는 어느 테이블에도 저장하지 않는다.** `listing_raw`에 넣는 HTML은 `app/crawler/sanitize.py`로 스크립트, 판매자 영역, 전화번호 형태, 번호판 뒤 4자리를 지운 것이다.

### 새 사이트 추가

`app/crawler/base.py`의 `SiteCrawler`(`fetch_list`, `fetch_detail`)를 구현하고 `app/crawler/__main__.py`의 `SITES`에 등록한다.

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

수집기 테스트(`tests/crawler`)는 `tests/fixtures/kbchachacha/`에 저장한 HTML(딜러 정보 제거본)로 네트워크 없이 실행합니다.

`tests/integration/test_replay.py`는 같은 HTML로 수집을 두 번 재생해 중복이 생기지 않는지 확인합니다. `MOVI_DB_TEST_URL`이 있을 때만 실행되며, initdb와 main-back Flyway를 적용한 **빈 임시 DB**에서만 실행합니다(비어 있지 않으면 실패).

## 프로젝트 구조

```
app/
├── main.py          # FastAPI 엔트리포인트
├── worker.py        # Worker 엔트리포인트 (placeholder, #4)
├── api/
│   └── health.py    # GET /health/live, /health/ready
├── core/
│   ├── config.py    # 환경변수 설정 (pydantic-settings, DB 비밀번호 파일)
│   └── logging.py   # 기본 로깅, JSON 로깅
├── crawler/
│   ├── __main__.py  # 수동 실행 CLI
│   ├── base.py      # 사이트별 수집기 인터페이스·데이터 구조
│   ├── http.py      # 요청 규칙 (간격, 재시도, 차단 감지, 요청 상한)
│   ├── kbchachacha.py  # KB차차차 목록·상세 파서와 수집기
│   ├── normalize.py # 값 변환 규칙
│   ├── sanitize.py  # 원본 HTML에서 판매자 정보 제거
│   ├── store.py     # DB 반영 (upsert, 하위 항목 교체, 판매 종료)
│   └── runner.py    # 실행 1회 처리 순서
└── db/
    ├── engine.py    # 엔진·연결 풀·세션
    └── tables.py    # market·ingestion 테이블 매핑 (Flyway가 만든 테이블)
tests/               # pytest (crawler/: 파서·규칙, integration/: 임시 DB 재생)
tests/fixtures/kbchachacha/  # 저장한 HTML (딜러 정보 제거)
docker/postgres/initdb/  # DB 계정·스키마 (서버 initdb와 동일)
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
