"""Restricted-role connections for the disposable PostgreSQL cluster."""

from contextlib import contextmanager

import psycopg

from cloud.db import connect


def restricted(prefix):
    @contextmanager
    def role(domain):
        with connect(domain) as db:
            db.conn.execute(
                psycopg.sql.SQL("SET ROLE {}").format(
                    psycopg.sql.Identifier(prefix + "_" + domain)
                )
            )
            yield db

    return role
