#!/usr/bin/env bash
# Inventory only. Do not alter packages, routing, rules, services or APT metadata.
set -euo pipefail
export LC_ALL=C
. /etc/os-release
[[ $ID == ubuntu && $VERSION_ID == 20.04 ]] || exit 1
echo "Ubuntu $VERSION_ID / read-only review"
curl -fsS --max-time 5 --noproxy '*' http://127.0.0.1:8765/readyz
echo
if command -v pro >/dev/null; then
    pro status | awk '/^esm-|not attached/{print $1,$2,$3,$4,$5,$6}'
fi
echo "Cached security candidates by origin (no repository refresh)"
/usr/bin/python3 - <<'PY'
import apt
from collections import Counter
counts=Counter()
for package in apt.Cache():
    if package.is_upgradable:
        for origin in package.candidate.origins:
            if 'security' in origin.archive.lower():
                counts[origin.archive]+=1
                break
print(dict(counts))
PY
echo "Active services"
for svc in chamber-relay mosquitto nginx apache2; do
    printf '%s ' "$svc"
    systemctl is-active "$svc" || true
done
echo "Listening ports (IP addresses omitted)"
ss -H -lntu | awk '{addr=$5; sub(/^.*:/,"",addr);print $1,addr}' | sort -u
echo "Firewall policies / rule counts only"
sudo ufw status | head -n 1
for tool in iptables-save ip6tables-save; do
    sudo "$tool" -t filter | awk '/^:(INPUT|OUTPUT|FORWARD) /{print $1,$2} /^-A /{n++} END{print "rules",n+0}'
done
if command -v nft >/dev/null; then
    sudo nft list ruleset | awk '/hook input|hook forward/{n++} END{print "nft input/forward hooks",n+0}'
fi
if [[ -f /var/run/reboot-required ]]; then echo 'Reboot pending (no action)'; fi
curl -fsS --max-time 5 --noproxy '*' http://127.0.0.1:8765/readyz
echo
