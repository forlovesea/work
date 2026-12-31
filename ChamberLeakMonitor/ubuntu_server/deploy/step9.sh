#!/usr/bin/env bash
# Run from a normal Ubuntu login. Only namespace and broker setup need sudo.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $EUID != 0 ]] || { echo 'Run bash deploy/step9.sh as a normal user'; exit 1; }
test -x .venv/bin/python
test -r ../protocol/fixtures/status.json
systemctl is-active --quiet mosquitto
systemctl is-active --quiet chamber-relay
curl -fsS --max-time 4 http://127.0.0.1:8765/readyz
echo
sudo -v
sudo unshare --net -- bash -eu -c '
    ip link set lo up
    [[ $(readlink /proc/self/ns/net) != "$(readlink /proc/1/ns/net)" ]]
    tmp=$(mktemp -d /run/chamber-step9.XXXXXXXX)
    cleanup() {
        if [[ -n ${pid:-} ]]; then
            kill "$pid" 2>/dev/null || true
            wait "$pid" 2>/dev/null || true
        fi
        rm -f -- "$tmp/test.conf"
        rmdir -- "$tmp"
    }
    trap cleanup EXIT
    chgrp mosquitto "$tmp"
    chmod 750 "$tmp"
    cat > "$tmp/test.conf" <<EOF
listener 8883 127.0.0.1
allow_anonymous false
password_file /etc/mosquitto/chamber.passwd
acl_file /etc/mosquitto/chamber.acl
cafile /etc/mosquitto/certs/chamber-ca.crt
certfile /etc/mosquitto/certs/chamber-server.crt
keyfile /etc/mosquitto/certs/chamber-server.key
tls_version tlsv1.2
require_certificate false
persistence false
log_dest stderr
log_type error
EOF
    chgrp mosquitto "$tmp/test.conf"
    chmod 640 "$tmp/test.conf"
    runuser -u mosquitto -- /usr/sbin/mosquitto -c "$tmp/test.conf" &
    pid=$!
    sleep 1
    kill -0 "$pid"
    ss -lnt | grep -q "127.0.0.1:8883 "
    echo "Isolated loopback broker started"
    runuser -u "$SUDO_USER" -- .venv/bin/python -m step9 "$(readlink /proc/self/ns/net)"
'
echo 'Original Relay after test'
curl -fsS --max-time 4 http://127.0.0.1:8765/readyz
echo
