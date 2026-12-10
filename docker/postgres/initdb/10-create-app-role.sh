#!/bin/bash
# 최초 초기화(빈 데이터 디렉터리) 시에만 실행됨.
# movi_app: 비SUPERUSER, 최소 권한. 비밀번호는 secrets 파일에서 읽고 로그에 남기지 않음.
set -euo pipefail
APP_PW="$(cat /run/secrets/movi_app_password)"
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v app_pw="$APP_PW" <<'SQL'
SET log_statement = 'none';
CREATE ROLE movi_app LOGIN PASSWORD :'app_pw'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
REVOKE ALL ON DATABASE movi FROM PUBLIC;
GRANT CONNECT, TEMPORARY ON DATABASE movi TO movi_app;
-- public 스키마는 Spring(movi_app) 전용: 다른 계정의 기본 USAGE 제거, movi_app에 테이블 생성 권한 부여
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE, CREATE ON SCHEMA public TO movi_app;
SQL
