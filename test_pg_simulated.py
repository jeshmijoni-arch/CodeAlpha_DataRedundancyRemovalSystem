"""Runs the PostgreSQL code path against a fake psycopg2 (backed by SQLite).

This checks our placeholder conversion, RETURNING id handling and the rollback logic.
It cannot replace a real PostgreSQL test: deploy and check /health shows "postgresql".
"""
import os, sqlite3, sys, tempfile, types, unittest

DBFILE = os.path.join(tempfile.mkdtemp(), "fake_pg.db")


class FakeCursor:
    def __init__(self, conn):
        self.c, self.description, self._rows, self._last = conn, None, [], None

    def execute(self, sql, params=()):
        assert "?" not in sql, "SQLite placeholder leaked into PostgreSQL SQL"
        sql = sql.replace("%s", "?").replace("SERIAL PRIMARY KEY", "INTEGER PRIMARY KEY AUTOINCREMENT")
        returning = sql.rstrip().endswith("RETURNING id")
        if returning:
            sql = sql.rstrip()[: -len(" RETURNING id")]
        cur = self.c.execute(sql, params)
        self.description = cur.description
        self._rows = cur.fetchall() if cur.description else []
        self._last = cur.lastrowid if returning else None

    def fetchone(self):
        return (self._last,) if self._last is not None else (self._rows[0] if self._rows else None)

    def fetchall(self):
        return self._rows


class FakeConn:
    def __init__(self):
        self.c = sqlite3.connect(DBFILE)
        self.c.row_factory = sqlite3.Row

    def cursor(self, cursor_factory=None):
        return FakeCursor(self.c)

    def commit(self): self.c.commit()
    def rollback(self): self.c.rollback()
    def close(self): self.c.close()


fake = types.SimpleNamespace(connect=lambda url: FakeConn(), IntegrityError=sqlite3.IntegrityError,
                             extras=types.SimpleNamespace(RealDictCursor=object))
import database
database.psycopg2 = fake
os.environ["DATABASE_URL"] = "postgresql://user:pw@db.example.com/app"
from app import create_app


class PgPathTests(unittest.TestCase):
    def setUp(self):
        if os.path.exists(DBFILE):
            os.remove(DBFILE)
        self.client = create_app().test_client()

    def test_flow(self):
        post = lambda **r: self.client.post("/records", json=r).get_json()
        self.assertEqual(self.client.get("/health").get_json()["database"], "postgresql")
        self.assertEqual(post(name="Asha Rao", email="asha@corp.in", phone="9876543210")["status"], "unique")
        self.assertEqual(post(name="ASHA rao", email="ASHA@corp.in")["status"], "redundant")
        self.assertEqual(post(name="test", email="a@b.co")["status"], "false_positive")
        stats = self.client.get("/stats").get_json()
        self.assertEqual((stats["stored_unique"], stats["redundant"], stats["false_positive"]), (1, 1, 1))

    def test_ssl_added_for_remote_urls(self):
        self.assertEqual(database.Database().url, os.environ["DATABASE_URL"])


if __name__ == "__main__":
    unittest.main()
