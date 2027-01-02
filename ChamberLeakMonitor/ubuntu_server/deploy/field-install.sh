#!/usr/bin/env bash
# Install the isolated loopback service only. Never write nginx or firewall rules.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $EUID == 0 ]]
python=/opt/chamber-relay/venv/bin/python
test -x "$python"
id chamberrelay >/dev/null
dest=/opt/chamber-field
data=/var/lib/chamber-field
unit=/etc/systemd/system/chamber-field.service
if [[ -e "$dest" || -e "$unit" ]] || ss -H -ltn 'sport = :18765' | grep -q .; then
    echo "Existing field installation or port in use. No changes."
    exit 1
fi
"$python" -B -c 'import sys; assert sys.version_info[:2]==(3,10); import app.field_gateway'
install -d -m 0755 "$dest/ubuntu_server/app" "$dest/protocol/schemas"
install -m 0644 app/*.py "$dest/ubuntu_server/app/"
install -m 0644 ../protocol/schemas/*.json "$dest/protocol/schemas/"
install -d -m 0700 -o chamberrelay -g chamberrelay "$data"
(cd "$dest/ubuntu_server" && runuser -u chamberrelay -- "$python" -B -m app.field_gateway init)
install -m 0644 deploy/chamber-field.service "$unit"
systemctl daemon-reload
systemctl enable --now chamber-field
curl --retry 8 --retry-connrefused --retry-delay 1 --max-time 5 --noproxy '*' -fsS http://127.0.0.1:18765/field-health
echo
echo "Only loopback 18765 installed. No public listener configured."
