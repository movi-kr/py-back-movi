#!/bin/bash
# 로컬·CI용 DB 비밀번호 파일 생성 (compose.local.yaml 전용, 서버에서는 사용하지 않음)
# 이미 있는 파일은 유지한다. ./secrets 는 Git에서 제외된다.
#
# 파일 권한이 0644인 이유: Compose 파일 secret은 호스트 파일을 그대로 마운트하므로,
# postgres(uid 999)와 앱(uid 10002) 컨테이너가 읽을 수 있어야 한다.
# 대신 디렉터리를 0700으로 막아 호스트의 다른 사용자는 접근할 수 없다.
set -euo pipefail

DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)/secrets"
mkdir -p "$DIR"
chmod 700 "$DIR"

for name in postgres_admin_password movi_app_password movi_ingestion_password movi_owner_password; do
  f="$DIR/$name"
  if [[ -s "$f" ]]; then
    echo "유지: secrets/$name"
  else
    openssl rand -hex 32 > "$f"
    echo "생성: secrets/$name"
  fi
  chmod 644 "$f"
done
