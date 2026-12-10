#!/bin/bash
# 최초 초기화(빈 데이터 디렉터리) 시에만 실행됨.
# movi_ingestion: Python(py-back-movi) 전용, 비SUPERUSER. ingestion 스키마만 소유.
# 비밀번호는 secrets 파일에서 읽고 로그에 남기지 않음.
set -euo pipefail
ING_PW="$(cat /run/secrets/movi_ingestion_password)"
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" \
     -v ing_pw="$ING_PW" -f /docker-entrypoint-initdb.d/ingestion-role.psql
