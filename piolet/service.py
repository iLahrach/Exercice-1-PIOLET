import sqlite3
import time
from contextlib import closing

from .catalog import PRODUCTS
from .intent import interpret
from .orders import migrate, order


def setup(path):
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS stock(sku TEXT PRIMARY KEY,n INTEGER CHECK(n>=0));
        CREATE TABLE IF NOT EXISTS quotes(chat TEXT PRIMARY KEY,version INTEGER,sku TEXT,n INTEGER,state TEXT);
        CREATE TABLE IF NOT EXISTS sales(chat TEXT,version INTEGER,sku TEXT,n INTEGER,cents INTEGER,
                                         PRIMARY KEY(chat,version));
        CREATE TABLE IF NOT EXISTS events(id TEXT PRIMARY KEY,state TEXT,reply TEXT);
        """)
        db.executemany(
            "INSERT OR IGNORE INTO stock VALUES(?,?)",
            [(k, v[3]) for k, v in PRODUCTS.items()],
        )
        migrate(db)


def handle(path, cfg, line, msg, gateway):
    sender, kind = msg["from"], msg["type"]
    key = line + ":" + msg["id"]
    with closing(sqlite3.connect(path)) as db:
        if not line or line != cfg["shop"]:
            return
        if db.execute("SELECT 1 FROM events WHERE id=?", (key,)).fetchone():
            return
        if kind == "audio":
            text = gateway.transcribe(gateway.download(msg["audio"]["id"]))
        elif kind == "text":
            text = msg["text"]["body"]
        else:
            return

        # All remote inference completes before acquiring the SQLite write lock.
        intent = None
        if text is not None:
            pending = db.execute(
                "SELECT product FROM drafts WHERE chat=? AND expires>?",
                (line + ":" + sender, time.time()),
            ).fetchone()
            intent = interpret(
                text, awaiting_format=bool(pending and pending[0] == "wet")
            )
        with db:
            db.execute("BEGIN IMMEDIATE")
            if not db.execute(
                "INSERT OR IGNORE INTO events VALUES(?,'ignored',NULL)", (key,)
            ).rowcount:
                return
            if intent:
                reply = order(db, line + ":" + sender, intent)
            else:
                return
            db.execute(
                "UPDATE events SET state='sending',reply=? WHERE id=?", (reply, key)
            )
        try:
            gateway.send(line, sender, reply, None)
        except Exception:
            with db:
                db.execute("UPDATE events SET state='uncertain' WHERE id=?", (key,))
            raise
        with db:
            db.execute("UPDATE events SET state='accepted' WHERE id=?", (key,))
