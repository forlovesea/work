#!/usr/bin/env bash
# Local inventory only. No remote probes, package changes, service reloads or firewall writes.
set -euo pipefail
export LC_ALL=C
cd "$(dirname "$0")/.."
echo 'Review only. This script never authorizes public access.'
curl --noproxy '*' -fsS --max-time 5 http://127.0.0.1:8765/readyz
echo
for unit in chamber-relay mosquitto nginx apache2 certbot.timer; do
    printf '%s ' "$unit"
    systemctl is-active "$unit" || true
done
printf 'NTP '
timedatectl show -p NTPSynchronized --value
cert=/etc/letsencrypt/live/batterywatch-ip/fullchain.pem
if sudo test -r "$cert"; then
    sudo openssl x509 -in "$cert" -noout -enddate
    if ! sudo openssl x509 -in "$cert" -checkend 172800 -noout; then
        echo 'HOLD certificate expires within 48h or is invalid'
    fi
else
    echo 'HOLD certificate missing'
fi
sudo ufw status | sed -n '1p'
for tool in iptables-save ip6tables-save; do
    sudo "$tool" -t filter | awk '/^:INPUT / {print "INPUT",$2} /^-A INPUT / {n++} END{print "INPUT rule count",n+0}'
done
ss -H -lnt | awk '
{addr=$4;port=addr;sub(/^.*:/,"",port);sub(/:[0-9]+$/,"",addr)
if(port ~ /^(11443|8765|18765|8883|18080)$/) {
    localonly=(addr=="127.0.0.1" || addr=="[::1]")
    print port,localonly?"loopback":"HOLD non-loopback listener"
    if(port==11443) used=1
}}
END{print used?"11443 already bound":"11443 not listening"}'
echo 'HOLD - review existing services, firewall, patch coverage, certificate renewal and access policy before exposure.'
curl --noproxy '*' -fsS --max-time 5 http://127.0.0.1:8765/readyz
echo
