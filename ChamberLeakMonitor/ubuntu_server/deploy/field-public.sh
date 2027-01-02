#!/usr/bin/env bash
# Add one IPv4 TLS listener. Existing Nginx workers reload gracefully.
set -euo pipefail
cd "$(dirname "$0")/.."
[[ $EUID == 0 ]]
ip=${1:?Supply the public IPv4 address}
target=/etc/nginx/conf.d/chamber-field.conf
if [[ -e "$target" || -L "$target" ]]; then
    echo 'Configuration already exists. No changes.'
    exit 1
fi
systemctl is-active --quiet nginx
nginx -t
bash deploy/field-check.sh "$ip"
tmp=$(mktemp /etc/nginx/conf.d/.chamber-field.XXXXXXXX)
installed=no
rollback(){
    rm -f -- "$tmp"
    if [[ $installed == yes ]]; then
        rm -f -- "$target"
        nginx -t && systemctl reload nginx
        echo 'New listener configuration removed.'
    fi
}
trap rollback EXIT
sed '1d;s/listen 127\.0\.0\.1:11443 ssl;/listen 0.0.0.0:11443 ssl;/' deploy/field-loopback.conf.example > "$tmp"
grep -Fq 'listen 0.0.0.0:11443 ssl;' "$tmp"
chmod 0644 "$tmp"
ln "$tmp" "$target"
installed=yes
nginx -t
systemctl reload nginx
check(){
    local code
    code=$(curl --connect-to "$ip:11443:127.0.0.1:11443" --max-time 6 --noproxy '*' -sS -o /dev/null -w '%{http_code}' "https://$ip:11443/$1") || return 1
    [[ "$code" == "$2" ]]
}
for attempt in 1 2 3 4 5; do
    if check mobile/v1/state 401 && check field-health 404; then
        curl -fsS --max-time 5 --noproxy '*' http://127.0.0.1:8765/readyz
        echo
        installed=no
        echo 'TLS listener ready. External reachability still requires a test from another network.'
        exit 0
    fi
    sleep 1
done
echo 'Listener validation failed.'
exit 1
