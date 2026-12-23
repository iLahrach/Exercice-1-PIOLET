"""Initialize the standalone SQLite store."""

import sqlite3
from contextlib import closing

from piolet.domain.catalog import PRODUCTS
from piolet.orders import migrate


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
