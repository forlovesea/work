#!/usr/bin/env bash
set -eu
. /etc/os-release
printf 'OS %s, arch %s\n' "$PRETTY_NAME" "$(uname -m)"
command -v pro >/dev/null && pro status || echo 'Check Ubuntu Pro/ESM status manually'
command -v ss >/dev/null && ss -ltn | grep -E ':(443|5432|8765|8883) ' || true
command -v timedatectl >/dev/null && timedatectl show -p NTPSynchronized || true
PY=${PYTHON310:-python3.10}
"$PY" -c 'import sys,venv,ssl,ensurepip; print(sys.executable,sys.version,ssl.OPENSSL_VERSION); assert sys.version_info[:2]==(3,10)'
command -v systemctl
command -v curl
echo 'No changes made. Confirm runtime security support before deployment.'
