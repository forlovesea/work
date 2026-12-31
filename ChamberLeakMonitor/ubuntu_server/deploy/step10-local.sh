#!/usr/bin/env bash
# Local-only TLS test. No system service reload or firewall changes.
set -euo pipefail
[[ $EUID == 0 ]] || { echo "Run sudo bash deploy/step10-local.sh"; exit 1; }
umask 077
cd /
cert=/etc/letsencrypt/live/batterywatch-ip
py=/opt/chamber-relay/venv/bin/python
test -x "$py"
test -r /etc/chamber-relay/initial-tokens.json || { echo "Initial tokens unavailable; stop."; exit 1; }
test -r "$cert/privkey.pem"
openssl x509 -in "$cert/fullchain.pem" -noout -enddate -checkend 3600
address=$(openssl x509 -in "$cert/fullchain.pem" -noout -ext subjectAltName |
    grep -oE 'IP Address:([0-9]{1,3}\.){3}[0-9]{1,3}' | head -1 | cut -d: -f2)
[[ -n "$address" ]] || { echo 'IPv4 SAN missing'; exit 1; }
if [[ -n $(ss -H -lnt 'sport = :11443') ]]; then
    echo '11443 already in use; original service untouched'
    exit 1
fi
curl -fsS --noproxy '*' --max-time 4 http://127.0.0.1:8765/readyz
echo
tmp=$(mktemp -d /run/chamber-https.XXXXXXXX)
pid=''
cleanup() {
    if [[ -n "$pid" ]]; then
        kill -TERM "$pid" 2>/dev/null || true
        wait "$pid" 2>/dev/null || true
    fi
    if [[ "$tmp" == /run/chamber-https.???????? ]]; then
        rm -rf -- "$tmp"
    fi
}
trap cleanup EXIT
cat > "$tmp/nginx.conf" <<'NGINX'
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
    map $http_upgrade $connection_upgrade {
        default upgrade;
        '' close;
    }
    server {
        listen 127.0.0.1:11443 ssl;
        ssl_protocols TLSv1.2 TLSv1.3;
        ssl_certificate /etc/letsencrypt/live/batterywatch-ip/fullchain.pem;
        ssl_certificate_key /etc/letsencrypt/live/batterywatch-ip/privkey.pem;
        location = /api/v1/devices/CHAMBER_01/state {
            limit_except GET { deny all; }
            proxy_pass http://127.0.0.1:8765;
            proxy_buffering off;
        }
        location = /api/v1/ws/state {
            limit_except GET { deny all; }
            proxy_pass http://127.0.0.1:8765;
            proxy_http_version 1.1;
            proxy_set_header Upgrade $http_upgrade;
            proxy_set_header Connection $connection_upgrade;
            proxy_buffering off;
            proxy_read_timeout 45s;
        }
        location / { return 404; }
    }
}
NGINX
/usr/sbin/nginx -t -p "$tmp/" -c "$tmp/nginx.conf"
/usr/sbin/nginx -p "$tmp/" -c "$tmp/nginx.conf" &
pid=$!
sleep 1
kill -0 "$pid"
[[ $(cat "$tmp/nginx.pid") == "$pid" ]]
echo 'Local TLS proxy active on 127.0.0.1:11443'
"$py" -I - "$address" <<'PY'
import asyncio, http.client, ipaddress, json, socket, ssl, sys
from pathlib import Path
from contextlib import AsyncExitStack
import websockets

address = str(ipaddress.IPv4Address(sys.argv[1]))
ctx = ssl.create_default_context()
tokens = json.loads(Path('/etc/chamber-relay/initial-tokens.json').read_text())
users = ['operator','viewer2','viewer3','viewer4','viewer5']

def check(value, message):
    if not value:
        raise RuntimeError(message)

def get_state(token=None):
    # Validate the IP SAN from the certificate but connect only to loopback.
    conn = http.client.HTTPSConnection(address, 11443, timeout=5, context=ctx)
    try:
        with socket.create_connection(('127.0.0.1',11443),timeout=5) as raw:
            conn.sock = ctx.wrap_socket(raw,server_hostname=address)
            headers = {'Authorization':'Bearer '+token} if token else {}
            conn.request('GET','/api/v1/devices/CHAMBER_01/state',headers=headers)
            response = conn.getresponse()
            check(response.status==(200 if token else 401),f'HTTPS status {response.status}')
            return json.loads(response.read())
    finally:
        conn.close()

async def main():
    get_state()
    print('TLS chain + IP SAN / anonymous HTTPS 401 PASS')
    snapshots = await asyncio.gather(*(asyncio.to_thread(get_state,tokens[u]) for u in users))
    check(all(s.get('device_id')=='CHAMBER_01' for s in snapshots),'Unexpected device')
    print('HTTPS authenticated state 5/5 PASS')
    async with AsyncExitStack() as stack:
        clients = []
        for u in users:
            ws = await stack.enter_async_context(websockets.connect(
                'wss://'+address+':11443/api/v1/ws/state',
                host='127.0.0.1',port=11443,server_hostname=address,ssl=ctx,
                additional_headers={'Authorization':'Bearer '+tokens[u]},
                proxy=None,open_timeout=5,close_timeout=2))
            clients.append(ws)
        messages = await asyncio.wait_for(asyncio.gather(*(ws.recv() for ws in clients)),6)
        for s,raw in zip(snapshots,messages):
            m=json.loads(raw)
            check(m.get('type')=='state' and m.get('device_id')=='CHAMBER_01'
                  and m['revision']>=s['revision'],'Invalid state snapshot')
        print('WSS state 5/5 PASS; waiting for heartbeat')
        async def heartbeat(ws):
            while json.loads(await ws.recv()).get('type')!='heartbeat':
                pass
        await asyncio.wait_for(asyncio.gather(*(heartbeat(ws) for ws in clients)),22)
        print('WSS heartbeat 5/5 PASS')
asyncio.run(main())
PY
cleanup
trap - EXIT
echo 'Temporary proxy stopped'
curl -fsS --noproxy '*' --max-time 4 http://127.0.0.1:8765/readyz
echo
echo 'STEP 10 LOCAL PASS'
