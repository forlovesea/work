#!/usr/bin/env bash
# Read-only checks for the dedicated service and proposed TLS listener.
set -euo pipefail
cd "$(dirname "$0")/.."
ip=${1:?Supply the public IPv4 address}
[[ "$ip" =~ ^[0-9]+[.][0-9]+[.][0-9]+[.][0-9]+$ ]]
cert=/etc/letsencrypt/live/batterywatch-ip
echo "Proposed endpoint $ip:11443"
echo "Existing Relay"
curl -fsS --max-time 5 --noproxy '*' http://127.0.0.1:8765/readyz
echo
echo "Field gateway"
curl -fsS --max-time 5 --noproxy '*' http://127.0.0.1:18765/field-health
echo
status=$(curl -sS --max-time 5 --noproxy '*' -o /dev/null -w '%{http_code}' http://127.0.0.1:18765/mobile/v1/state)
echo "Anonymous state HTTP $status"
[[ $status == 401 ]]
if ss -H -lnt 'sport = :11443' | grep -q .; then
    echo 'HOLD TCP 11443 already listening'
    exit 1
fi
echo "TCP 11443 free"
sudo openssl x509 -in "$cert/fullchain.pem" -noout -enddate -checkend 86400
sudo openssl verify -purpose sslserver -verify_ip "$ip" -CApath /etc/ssl/certs -untrusted "$cert/chain.pem" "$cert/cert.pem"
echo "Local checks passed. No public listener was opened."
