#!/bin/bash
# 최초 초기화(빈 데이터 디렉터리) 시에만 실행됨.
# movi_app: 비SUPERUSER, 최소 권한. 비밀번호는 psql이 secrets 파일을 직접 읽음
# (프로세스 인자·환경변수·로그에 남기지 않음).
set -euo pipefail
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<'SQL'
\set app_pw `cat /run/secrets/movi_app_password`
SET log_statement = 'none';
-- 파일을 읽지 못하면 \set 결과가 빈 값이 되어 비밀번호 없는 계정이 조용히 만들어지므로 즉시 실패시킨다
SELECT length(:'app_pw') > 0 AS app_pw_ok \gset
\if :app_pw_ok
\else
  DO $$ BEGIN RAISE EXCEPTION 'movi_app 비밀번호를 읽지 못했습니다 (/run/secrets/movi_app_password)'; END $$;
\endif
CREATE ROLE movi_app LOGIN PASSWORD :'app_pw'
  NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
REVOKE ALL ON DATABASE movi FROM PUBLIC;
GRANT CONNECT, TEMPORARY ON DATABASE movi TO movi_app;
-- public 스키마: 다른 계정의 기본 USAGE 제거. 테이블은 Flyway(movi_owner)가 market·ingestion에 만들므로 movi_app은 USAGE만
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO movi_app;
SQL
