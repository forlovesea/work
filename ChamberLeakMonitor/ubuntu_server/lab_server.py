"""Transient test backend for a separately configured TLS proxy on port 11443."""
from pathlib import Path
import secrets
import sys
import tempfile
import uvicorn
from app.lab import laboratory
from app.mobile import USERS, issue

if __name__ == '__main__':
    if not sys.stdout.isatty():
        raise SystemExit('Use a private interactive terminal without output redirection.')
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        key = secrets.token_urlsafe(32)
        print('BENCH ONLY - operator can request a physical test-load change. Never share this output. Codes expire in 10 minutes.')
        print('station', key)
        for user in USERS:
            print(user, issue(directory, user))
        uvicorn.run(laboratory(directory, key),host='127.0.0.1',port=18765,
                    ws_max_size=262144,ws_per_message_deflate=False,access_log=False)
