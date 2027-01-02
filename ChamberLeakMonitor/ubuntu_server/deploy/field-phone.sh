#!/usr/bin/env bash
set -euo pipefail
[[ $EUID == 0 ]]
action=${1:?Use issue or revoke}
role=${2:?Use operator or viewer2 through viewer5}
[[ $action == issue || $action == revoke ]]
cd /opt/chamber-field/ubuntu_server
exec runuser -u chamberrelay -- /opt/chamber-relay/venv/bin/python -B -m app.field_gateway "$action" "$role"
