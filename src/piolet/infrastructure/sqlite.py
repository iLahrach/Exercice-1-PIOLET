"""Initialize the standalone SQLite store."""

import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from pathlib import Path

from piolet.application.turns import DeliveryState
from piolet.domain.catalog import PRODUCTS

from .turn_sql import SqlTurnEvents


@contextmanager
def connect(path: Path) -> Iterator[sqlite3.Connection]:
    with closing(sqlite3.connect(path)) as db:
        yield db


class SQLiteTurnEvents(SqlTurnEvents):
    """Serialize SQLite turn writes and tolerate duplicate event claims."""

    def __init__(self, db: sqlite3.Connection, event: str):
        super().__init__(db, event)

    def recorded(self) -> bool:
        return (
            self.db.execute("SELECT 1 FROM events WHERE id=?", (self.event,)).fetchone() is not None
        )

    @contextmanager
    def transaction(self) -> Iterator[None]:
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            yield

    def claim(self) -> bool:
        return bool(
            self.db.execute(
                "INSERT OR IGNORE INTO events VALUES(?,'ignored',NULL)", (self.event,)
            ).rowcount
        )

    def set_delivery(self, state: DeliveryState) -> None:
        with self.db:
            super().set_delivery(state)


def migrate(db: sqlite3.Connection) -> None:
    db.execute("""CREATE TABLE IF NOT EXISTS history(
        chat TEXT, version INTEGER, sku TEXT, n INTEGER, cents INTEGER, state TEXT,
        PRIMARY KEY(chat,version))""")
    db.execute("""CREATE TABLE IF NOT EXISTS drafts(
        chat TEXT PRIMARY KEY, product TEXT, qty TEXT, area INTEGER, expires INTEGER)""")
    db.execute("""INSERT OR IGNORE INTO history
        SELECT chat,version,sku,n,cents,'sold' FROM sales""")
    for chat, version, sku, n, state in db.execute("SELECT * FROM quotes"):
        db.execute(
            "INSERT OR IGNORE INTO history VALUES(?,?,?,?,?,?)",
            (chat, version, sku, n, PRODUCTS[sku][2] * n, state),
        )


def setup(path: Path) -> None:
    with connect(path) as db, db:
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
