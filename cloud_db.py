"""PostgreSQL storage for the Vercel application."""
import os
import threading
from pathlib import Path

import psycopg
from psycopg.rows import dict_row


class Record(dict):
    """Support the same named and positional column access as sqlite3.Row."""
    def __getitem__(self, key):
        if isinstance(key, int):
            return tuple(self.values())[key]
        return super().__getitem__(key)


def records(cursor):
    make_dict = dict_row(cursor)
    return lambda values: Record(make_dict(values))


class Connection(psycopg.Connection):
    def execute(self, query, params=()):
        return super().execute(query.replace("?", "%s"), params)


_initialized = False
_schema_lock = threading.Lock()


def connect():
    global _initialized
    url = os.environ.get("DATABASE_URL") or os.environ.get("POSTGRES_URL")
    if not url:
        raise RuntimeError("Connect a PostgreSQL database in Vercel Storage.")
    db = Connection.connect(url, row_factory=records, connect_timeout=10, prepare_threshold=None)
    if not _initialized:
        try:
            with _schema_lock:
                if not _initialized:
                    with db.transaction():
                        db.execute("SELECT pg_advisory_xact_lock(27183001)")
                        schema = Path(__file__).with_name("cloud_schema.sql").read_text(encoding="utf-8")
                        for command in schema.split(";"):
                            if command.strip():
                                db.execute(command)
                    _initialized = True
        except Exception:
            db.close()
            raise
    return db

