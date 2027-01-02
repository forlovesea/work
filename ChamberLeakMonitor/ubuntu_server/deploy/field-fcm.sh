#!/usr/bin/env bash
# Run from an existing v0.0.22 chamber-field installation.
set -euo pipefail
[[ $EUID == 0 ]]
py=/opt/chamber-relay/venv/bin/python
target=/etc/chamber-field-fcm
cd /opt/chamber-field/ubuntu_server
test -f app/field_push.py
case "${1:-}" in
  configure)
    [[ $# == 3 && $2 == /* && $3 == /* ]]
    if [[ -e "$target" ]]; then echo "Existing configuration preserved"; exit 1; fi
    tmp=$(mktemp -d /etc/chamber-fcm.XXXXXXXX)
    trap 'rm -f "$tmp/google-services.json" "$tmp/service-account.json"; rmdir "$tmp"' EXIT
    chgrp chamberrelay "$tmp"
    chmod 0750 "$tmp"
    install -o root -g chamberrelay -m 0640 "$2" "$tmp/google-services.json"
    install -o root -g chamberrelay -m 0640 "$3" "$tmp/service-account.json"
    runuser -u chamberrelay -- "$py" -B -m app.field_push validate "$tmp"
    mv -T "$tmp" "$target"
    trap - EXIT
    systemctl restart chamber-field
    curl --retry 8 --retry-connrefused --retry-delay 1 --max-time 5 --noproxy '*' -fsS http://127.0.0.1:18765/field-health
    ;;
  test)
    [[ $# == 2 ]]
    runuser -u chamberrelay -- "$py" -B -m app.field_push test "$2"
    ;;
  *) echo "configure /absolute/google-services.json /absolute/service-account.json | test operator"; exit 2;;
esac
