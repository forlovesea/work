#!/usr/bin/env bash
set -eu
systemctl is-active chamber-relay
curl --fail --silent --show-error http://127.0.0.1:8765/healthz
echo
code=$(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8765/api/v1/devices)
[[ "$code" == 401 ]] || { echo "Unexpected anonymous access result $code"; exit 1; }
echo 'Anonymous access blocked'
curl --fail --silent --show-error http://127.0.0.1:8765/readyz || { echo 'Not ready: check MQTT, DB and workers'; exit 2; }
echo
