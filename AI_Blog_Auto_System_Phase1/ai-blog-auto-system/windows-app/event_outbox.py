"""Validated event creation and durable delivery queue."""
import json
import sqlite3
import uuid
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit


def validate_url(url):
    url = url.strip()
    if any(c.isspace() or ord(c) < 32 or ord(c) == 127 for c in url) or "\\" in url:
        raise ValueError("서버 주소에 공백, 제어 문자 또는 역슬래시를 사용할 수 없습니다.")
    try:
        parsed = urlsplit(url)
        port = parsed.port
    except ValueError:
        raise ValueError("서버 주소와 포트를 확인하세요. 예: https://blog.example.com 또는 https://61.105.141.21:10443") from None
    if port == 0 or parsed.netloc.endswith(":"):
        raise ValueError("서버 포트는 1~65535 범위로 입력하세요.")
    if (parsed.username or parsed.password or parsed.query or parsed.fragment
            or not parsed.hostname or parsed.path not in ("", "/")):
        raise ValueError("서버 주소만 입력하세요. 계정정보, /api/v1 등의 경로, 쿼리, #은 제외합니다.")
    if parsed.scheme != "https" and not (
        parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost", "::1"}
    ):
        raise ValueError("원격 서버는 유효한 인증서의 HTTPS 주소가 필요합니다. 인증서의 도메인 또는 IP와 일치하는 https://서버주소[:포트]를 입력하세요. HTTP는 같은 PC의 localhost/127.0.0.1/[::1]에서만 허용됩니다.")
    return url.rstrip("/")


def create_event(device_id, event_type, payload):
    return {
        "event_id": str(uuid.uuid4()),
        "device_id": device_id,
        "event_type": event_type,
        "occurred_at": datetime.now(timezone.utc).isoformat(),
        "payload": payload,
    }


class Outbox:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as db, db:
            db.execute("CREATE TABLE IF NOT EXISTS outbox (event_id TEXT PRIMARY KEY, body TEXT NOT NULL)")

    def connect(self):
        return sqlite3.connect(str(self.path))

    def enqueue(self, event):
        with closing(self.connect()) as db, db:
            db.execute("INSERT INTO outbox VALUES (?,?)", (event["event_id"], json.dumps(event, ensure_ascii=False)))

    def flush(self, client, url, token):
        with closing(self.connect()) as db:
            rows = db.execute("SELECT event_id, body FROM outbox ORDER BY rowid").fetchall()
        sent = 0
        for event_id, body in rows:
            response = client.post(url + "/api/v1/events", headers={"X-Device-Token": token}, json=json.loads(body))
            response.raise_for_status()
            ack = response.json()
            if ack.get("event_id") != event_id or ack.get("accepted") is not True:
                raise ValueError("Invalid acknowledgement; event retained")
            with closing(self.connect()) as db, db:
                db.execute("DELETE FROM outbox WHERE event_id=?", (event_id,))
            sent += 1
        return sent
