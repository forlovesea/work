#!/bin/sh
set -eu
[ "$(id -u)" = 0 ] || { echo 'Run with sudo' >&2; exit 1; }
[ "$#" = 2 ] || { echo 'Usage: sudo sh install.sh fullchain.pem privkey.pem' >&2; exit 1; }
cert=$(realpath "$1")
key=$(realpath "$2")
cd "$(dirname "$0")"
python3 -c 'import sys,ssl,sqlite3; assert sys.version_info >= (3,10); ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER).load_cert_chain(*sys.argv[1:])' "$cert" "$key"
if ! id team-pcremote >/dev/null 2>&1; then
    useradd --system --user-group --home-dir /var/lib/team-pcremote --shell /usr/sbin/nologin team-pcremote
fi
etc=/etc/team-pcremote
install -d -m 0750 -o root -g team-pcremote "$etc"
install -d -m 0755 -o root -g root /opt/team-pcremote
install -o root -g root -m 0644 relay.py team_auth.py /opt/team-pcremote/
install -o root -g team-pcremote -m 0640 "$cert" "$etc/fullchain.pem"
install -o root -g team-pcremote -m 0640 "$key" "$etc/privkey.pem"
if [ ! -f "$etc/relay.env" ]; then install -m 0600 relay.env.example "$etc/relay.env"; fi
if [ ! -f "$etc/members.txt" ]; then install -o root -g team-pcremote -m 0640 members.example "$etc/members.txt"; fi
install -m 0644 team-pcremote-relay.service /etc/systemd/system/
systemctl daemon-reload
echo 'Configure /etc/team-pcremote/relay.env and members.txt, then enable and restart team-pcremote-relay.'
