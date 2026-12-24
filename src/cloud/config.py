"""Environment settings resolved separately at each Cloud Run role's boundary."""

import os
from dataclasses import dataclass, field

from piolet.config import whatsapp_line

DOMAINS = ("orders",)


def routing() -> dict[str, str]:
    line = whatsapp_line()
    if not line.isdigit():
        raise ValueError("Missing WhatsApp line")
    return {line: "orders"}


def worker_domain() -> str:
    return os.environ["DOMAIN"]


@dataclass(frozen=True)
class PostgresSettings:
    dsn: str = field(repr=False)
    connection: str | None


def postgres_settings(domain: str) -> PostgresSettings:
    if domain not in DOMAINS:
        raise ValueError("Unknown domain")
    return PostgresSettings(
        os.environ[domain.upper() + "_DSN"], os.getenv("SQL_CONNECTION")
    )


@dataclass(frozen=True)
class TaskSettings:
    queue: str
    url: str
    caller: str


def task_settings(domain: str) -> TaskSettings:
    prefix = domain.upper()
    return TaskSettings(
        os.environ["QUEUE_ROOT"] + "/queues/piolet-" + domain,
        os.environ[prefix + "_URL"],
        os.environ[prefix + "_CALLER"],
    )
