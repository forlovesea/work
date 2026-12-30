#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $EUID == 0 ]] || { echo 'Run with sudo'; exit 1; }
PY=${PYTHON310:-python3.10}
"$PY" -c 'import sys;assert sys.version_info[:2]==(3,10)'
root=/opt/chamber-relay
config=/etc/chamber-relay
unit=/etc/systemd/system/chamber-relay.service
for target in "$root" "$config" "$unit" /var/lib/chamber-relay; do
    if [[ -e "$target" ]]; then echo "Existing path: $target. Initial install stopped."; exit 1; fi
done
if id chamberrelay >/dev/null 2>&1; then echo 'Account already exists'; exit 1; fi
test -f ../protocol/schemas/status.v1.json
# Validate the download before provisioning system accounts.
"$PY" -m venv "$root/venv"
"$root/venv/bin/python" -m pip install --only-binary=:all: -r requirements.lock.txt
"$root/venv/bin/python" -m pip check
install -d "$root/ubuntu_server/app" "$root/protocol/schemas"
install -m 644 app/*.py "$root/ubuntu_server/app/"
install -m 644 ../protocol/schemas/*.json "$root/protocol/schemas/"
useradd --system --user-group --home-dir /var/lib/chamber-relay --shell /usr/sbin/nologin chamberrelay
install -d -m 750 -o root -g chamberrelay "$config"
install -d -m 700 -o chamberrelay -g chamberrelay /var/lib/chamber-relay
install -m 600 deploy/relay.env.example "$config/relay.env"
install -m 644 deploy/chamber-relay.service "$unit"
umask 077
(cd "$root/ubuntu_server" && "$root/venv/bin/python" -m app.setup "$config/keys.json") > "$config/initial-tokens.json"
chown root:chamberrelay "$config/keys.json"
chmod 640 "$config/keys.json"
systemctl daemon-reload
echo 'Installed, not started. See /etc/chamber-relay/relay.env and README.'
