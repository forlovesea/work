#!/usr/bin/env bash
# Run as the checkout owner, not as root. The test gets a loopback-only network.
set -euo pipefail
cd "$(dirname "$0")/.."
if [[ ${1:-} != --isolated ]]; then
    [[ $EUID != 0 ]] || { echo "Use bash deploy/step10-mobile-tls.sh without sudo"; exit 1; }
    test -x .venv/bin/python
    curl -fsS --noproxy '*' --max-time 5 http://127.0.0.1:8765/readyz
    echo
    sudo unshare --net -- bash deploy/step10-mobile-tls.sh --isolated
    echo "Original Relay:"
    curl -fsS --noproxy '*' --max-time 5 http://127.0.0.1:8765/readyz
    echo
    exit 0
fi
[[ $EUID == 0 && -n ${SUDO_USER:-} && $SUDO_USER != root ]]
[[ $(readlink /proc/self/ns/net) != "$(readlink /proc/1/ns/net)" ]]
ip link set lo up
umask 077
cert=/etc/letsencrypt/live/batterywatch-ip/fullchain.pem
openssl x509 -in "$cert" -noout -enddate -checkend 3600
address=$(openssl x509 -in "$cert" -noout -ext subjectAltName |
    grep -oE 'IP Address:([0-9]{1,3}\.){3}[0-9]{1,3}' | head -1 | cut -d: -f2)
[[ -n "$address" ]]
tmp=$(mktemp -d /run/chamber-mobile.XXXXXXXX)
pid=''
cleanup() {
    if [[ -n "$pid" ]]; then
        kill -TERM "$pid" 2>/dev/null || true
        wait "$pid" 2>/dev/null || true
    fi
    if [[ "$tmp" == /run/chamber-mobile.???????? ]]; then
        rm -rf -- "$tmp"
    fi
}
trap cleanup EXIT
{
cat <<'CONF'
daemon off;
worker_processes 1;
user www-data;
pid nginx.pid;
error_log stderr warn;
events { worker_connections 128; }
http {
    access_log off;
    client_body_temp_path client;
    proxy_temp_path proxy;
    fastcgi_temp_path fastcgi;
    uwsgi_temp_path uwsgi;
    scgi_temp_path scgi;
CONF
cat deploy/mobile-local.conf.example
echo
echo '}'
} > "$tmp/nginx.conf"
/usr/sbin/nginx -t -p "$tmp/" -c "$tmp/nginx.conf"
/usr/sbin/nginx -p "$tmp/" -c "$tmp/nginx.conf" &
pid=$!
sleep 1
kill -0 "$pid"
[[ $(cat "$tmp/nginx.pid") == "$pid" ]]
runuser -u "$SUDO_USER" -- .venv/bin/python -m mobile_probe "$address" "$(readlink /proc/self/ns/net)"
