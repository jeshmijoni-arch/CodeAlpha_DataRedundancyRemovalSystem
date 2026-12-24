"""Tiny database layer: PostgreSQL in the cloud (DATABASE_URL), SQLite locally.

Set the environment variable DATABASE_URL (postgresql://user:pass@host/dbname)
to store data in a cloud PostgreSQL database. Without it, a local SQLite file is used.
"""
import os
import sqlite3

try:
    import psycopg2
    import psycopg2.extras
except ImportError:  # only needed when DATABASE_URL is set
    psycopg2 = None

SQLITE_SCHEMA = """
CREATE TABLE IF NOT EXISTS records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL, email TEXT NOT NULL, phone TEXT,
    name_norm TEXT NOT NULL,
    email_norm TEXT NOT NULL UNIQUE,
    phone_norm TEXT UNIQUE,
    fingerprint TEXT NOT NULL UNIQUE,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS rejected (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    payload TEXT NOT NULL, status TEXT NOT NULL,
    reason TEXT NOT NULL, matched_id INTEGER, created_at TEXT NOT NULL
);
"""

PG_SCHEMA = [
    """CREATE TABLE IF NOT EXISTS records (
        id SERIAL PRIMARY KEY,
        name TEXT NOT NULL, email TEXT NOT NULL, phone TEXT,
        name_norm TEXT NOT NULL,
        email_norm TEXT NOT NULL UNIQUE,
        phone_norm TEXT UNIQUE,
        fingerprint TEXT NOT NULL UNIQUE,
        created_at TEXT NOT NULL
    )""",
    """CREATE TABLE IF NOT EXISTS rejected (
        id SERIAL PRIMARY KEY,
        payload TEXT NOT NULL, status TEXT NOT NULL,
        reason TEXT NOT NULL, matched_id INTEGER, created_at TEXT NOT NULL
    )""",
]


def to_pg(sql: str) -> str:
    """Our queries are written with SQLite-style '?' placeholders."""
    return sql.replace("?", "%s")


class Session:
    """One transaction. Commits on success, rolls back on error."""

    def __init__(self, db):
        self.db, self.conn = db, db.connect()

    def run(self, sql, params=()):
        """Execute and return all rows as dicts (empty list for non-SELECT)."""
        if self.db.is_pg:
            cur = self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
            cur.execute(to_pg(sql), params)
            return [dict(r) for r in cur.fetchall()] if cur.description else []
        cur = self.conn.execute(sql, params)
        return [dict(r) for r in cur.fetchall()] if cur.description else []

    def insert(self, sql, params=()):
        """Insert one row and return its new id."""
        if self.db.is_pg:
            cur = self.conn.cursor()
            cur.execute(to_pg(sql) + " RETURNING id", params)
            return cur.fetchone()[0]
        return self.conn.execute(sql, params).lastrowid

    def rollback(self):
        self.conn.rollback()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type:
            self.conn.rollback()
        else:
            self.conn.commit()
        self.conn.close()
        return False


class Database:
    def __init__(self, path="records.db", url=None):
        self.url = url or os.environ.get("DATABASE_URL")
        self.path = path
        self.is_pg = bool(self.url)
        if self.is_pg:
            if psycopg2 is None:
                raise RuntimeError("Install psycopg2-binary to use DATABASE_URL")
            self.IntegrityError = psycopg2.IntegrityError
        else:
            self.IntegrityError = sqlite3.IntegrityError
        self._create_tables()

    @property
    def kind(self):
        return "postgresql" if self.is_pg else "sqlite"

    def connect(self):
        if self.is_pg:
            url = self.url
            if "sslmode" not in url and "localhost" not in url and "127.0.0.1" not in url:
                url += ("&" if "?" in url else "?") + "sslmode=require"
            return psycopg2.connect(url)
        conn = sqlite3.connect(self.path)
        conn.row_factory = sqlite3.Row
        return conn

    def session(self):
        return Session(self)

    def _create_tables(self):
        conn = self.connect()
        try:
            if self.is_pg:
                cur = conn.cursor()
                for stmt in PG_SCHEMA:
                    cur.execute(stmt)
            else:
                conn.executescript(SQLITE_SCHEMA)
            conn.commit()
        finally:
            conn.close()
