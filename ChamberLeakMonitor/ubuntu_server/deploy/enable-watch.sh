#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $EUID == 0 ]]
py=/opt/chamber-relay/venv/bin/python
test -f /var/lib/chamber-field/field.sqlite
test -x "$py"
target=/opt/chamber-field/field_watch.py
install -m 0644 field_watch.py "$target"
"$py" -B "$target" configure
read -rp 'Send test email to the configured recipients? [yes/no] ' reply
[[ $reply == yes ]]
runuser -u chamberrelay -- "$py" -B "$target" test
read -rp 'After checking receipt, enable automatic leak and outage emails? [yes/no] ' reply
[[ $reply == yes ]]
install -m 0644 deploy/chamber-watch.service /etc/systemd/system/chamber-watch.service
systemctl daemon-reload
systemctl enable chamber-watch
systemctl restart chamber-watch
systemctl is-active chamber-watch
