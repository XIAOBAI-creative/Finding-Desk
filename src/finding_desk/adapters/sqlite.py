import json
import sqlite3
from contextlib import contextmanager

from ..domain.merge import Plan


class View:
    def __init__(self, db):
        self.db = db

    def get(self, key):
        row = self.db.execute(
            "SELECT body FROM records WHERE pk='DEMO' AND sk=?", (key,)
        ).fetchone()
        return json.loads(row[0]) if row else None

    def query(self, prefix, limit=None, before=None):
        upper = prefix + (f"{before:012d}" if before else "~")
        rows = self.db.execute(
            "SELECT body FROM records WHERE pk='DEMO' AND sk>=? AND sk<? ORDER BY sk DESC LIMIT ?",
            (prefix, upper, limit or -1),
        )
        return [json.loads(row[0]) for row in rows]


class SQLite:
    def __init__(self, path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.tx(True) as view:
            view.db.execute(
                "CREATE TABLE IF NOT EXISTS records(pk TEXT,sk TEXT,body TEXT,PRIMARY KEY(pk,sk))"
            )
            view.db.execute("""INSERT OR IGNORE INTO records VALUES('DEMO','META','{"rev":0}')""")

    @contextmanager
    def tx(self, write=False):
        db = sqlite3.connect(self.path, isolation_level=None, timeout=5)
        try:
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield View(db)
            db.commit()
        finally:
            db.close()  # uncommitted changes roll back, including partial writes

    def read(self, fn):
        with self.tx() as view:
            return fn(view, view.get("META")["rev"])

    def receipt(self, iid):
        with self.tx() as view:
            return view.get("I#" + iid)

    def mutate(self, build, iid=None):
        with self.tx(True) as view:
            if iid and (prior := view.get("I#" + iid)):
                return Plan(prior)
            plan = build(view.get("META")["rev"], {r["id"]: r for r in view.query("F#")})
            for k, v in plan.puts.items():
                verb = "INSERT OR REPLACE" if k.startswith("F#") or k == "META" else "INSERT"
                view.db.execute(verb + " INTO records VALUES('DEMO',?,?)", (k, json.dumps(v)))
            return plan
