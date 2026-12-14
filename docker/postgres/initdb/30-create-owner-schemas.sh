#!/bin/bash
# 최초 초기화(빈 데이터 디렉터리) 시에만 실행됨.
# movi_owner: 테이블 생성·변경 전용 계정 (main-back-movi Flyway만 사용). ingestion·market 스키마 소유.
# 비밀번호는 owner-schemas.psql이 secrets 파일을 직접 읽음 (프로세스 인자·환경변수·로그에 남기지 않음).
set -euo pipefail
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -f /docker-entrypoint-initdb.d/owner-schemas.psql
