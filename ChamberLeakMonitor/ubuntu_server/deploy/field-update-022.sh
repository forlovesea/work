#!/usr/bin/env bash
# Update only the dedicated field gateway. Keep station key, phone records and databases.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $EUID == 0 ]]
dest=/opt/chamber-field/ubuntu_server/app
python=/opt/chamber-relay/venv/bin/python
systemctl is-active --quiet chamber-field
check() {
    curl --retry 8 --retry-connrefused --retry-delay 1 --max-time 5 --noproxy '*' -fsS http://127.0.0.1:18765/field-health
}
check
"$python" -B -c 'import sys; assert sys.version_info[:2]==(3,10); import app.field_gateway'
files=(field_push.py mobile.py bench.py lab.py field_gateway.py guest.py)
backup=$(mktemp -d /var/backups/chamber-field-022.XXXXXXXX)
echo "Backup $backup"
for f in "${files[@]}"; do
    test -s "app/$f"
    if [[ -f "$dest/$f" ]]; then cp -p "$dest/$f" "$backup/$f"; fi
done
rollback() {
    trap - ERR
    for f in "${files[@]}"; do
        if [[ -f "$backup/$f" ]]; then cp -p "$backup/$f" "$dest/$f"
        elif [[ $f == guest.py || $f == field_push.py ]]; then rm -f "$dest/$f"; fi
    done
    systemctl restart chamber-field
    check
    echo "Restored previous field service"
    exit 1
}
trap rollback ERR
for f in "${files[@]}"; do install -m 0644 "app/$f" "$dest/$f"; done
systemctl restart chamber-field
check
trap - ERR
echo "Field gateway v0.0.22 ready"
