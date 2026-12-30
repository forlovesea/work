"""Single API worker. All database operations run outside the event loop."""
import asyncio
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor

class Store:
    def __init__(self, url):
        self.url = url
        self.pool = ThreadPoolExecutor(max_workers=1)

    def connect(self):
        self.pg = self.url.startswith(('postgresql:', 'postgres:'))
        if self.pg:
            import psycopg
            self.db = psycopg.connect(self.url, autocommit=True, connect_timeout=5)
        else:
            self.db = sqlite3.connect(self.url, isolation_level=None)
            self.db.execute('pragma journal_mode=WAL')
        self.db.execute("""CREATE TABLE IF NOT EXISTS relay_records(
            kind TEXT NOT NULL, id TEXT NOT NULL, payload TEXT NOT NULL,
            PRIMARY KEY(kind,id))""")

    async def run(self, fn, *args):
        return await asyncio.get_running_loop().run_in_executor(self.pool, fn, *args)

    def execute(self, sql, args=()):
        return self.db.execute(sql.replace('?', '%s') if self.pg else sql, args)

    def write(self, rows):
        self.execute('BEGIN')
        try:
            for kind, key, value in rows:
                self.execute("""INSERT INTO relay_records VALUES(?,?,?)
                    ON CONFLICT(kind,id) DO UPDATE SET payload=excluded.payload""",
                    (kind, key, json.dumps(value,allow_nan=False)))
            self.execute('COMMIT')
        except BaseException:
            self.execute('ROLLBACK')
            raise

    async def save(self, *rows):
        await self.run(self.write, rows)

    async def all(self, kind):
        def read():
            return {k:json.loads(v) for k,v in self.execute(
                'SELECT id,payload FROM relay_records WHERE kind=?',(kind,))}
        return await self.run(read)

    async def close(self):
        await self.run(self.db.close)
        self.pool.shutdown()
