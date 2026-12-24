"""PostgreSQL transactions and idempotent schema bootstrap. No implicit SQLite fallback."""

from contextlib import contextmanager
from pathlib import Path
from typing import TypedDict

import psycopg

from piolet.domain.catalog import PRODUCTS

from .config import DOMAINS as DOMAINS
from .config import postgres_settings


class SocketOptions(TypedDict, total=False):
    host: str
    dbname: str


class Database:
    """Use psycopg parameter binding for the shared SQL adapter."""

    def __init__(self, conn):
        self.conn = conn

    def execute(self, sql, args=()):
        return self.conn.execute(sql.replace("?", "%s"), args)

    def __enter__(self):
        self.tx = self.conn.transaction()
        self.tx.__enter__()
        return self

    def __exit__(self, *exc):
        return self.tx.__exit__(*exc)


@contextmanager
def connect(domain):
    settings = postgres_settings(domain)
    options: SocketOptions = {}
    if settings.connection:
        options = {"host": "/cloudsql/" + settings.connection, "dbname": domain}
    with psycopg.connect(
        settings.dsn,
        autocommit=True,
        connect_timeout=8,
        **options,
    ) as conn:
        conn.execute("SET TIME ZONE 'UTC'")
        conn.execute("SET lock_timeout = '60s'")
        yield Database(conn)


def migrate(domain):
    with connect(domain) as db, db:
        db.execute("SELECT pg_advisory_xact_lock(76001)")
        for name in ("common", domain):
            db.conn.execute(Path(__file__).with_name(name + ".sql").read_text(encoding="utf8"))
        if domain == "orders":
            for sku, product in PRODUCTS.items():
                db.execute(
                    "INSERT INTO stock VALUES(?,?) ON CONFLICT DO NOTHING",
                    (sku, product[3]),
                )


if __name__ == "__main__":
    import sys

    migrate(sys.argv[1])
