"""Compose the inline standalone turn with SQLite and provider adapters."""

import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any, Protocol

from .application.turns import Messaging, process_turn
from .infrastructure.order_sql import SqlOrders
from .infrastructure.sqlite import SQLiteTurnEvents, setup
from .intent import interpret
from .interfaces.messages import incoming

__all__ = ["handle", "setup"]


class Gateway(Messaging, Protocol):
    def transcribe(self, audio: bytes, /) -> str | None: ...


def handle(
    path: Path, cfg: dict[str, str], line: str, msg: dict[str, Any], gateway: Gateway
) -> None:
    if not line or line != cfg["shop"]:
        return
    with closing(sqlite3.connect(path)) as db:
        events = SQLiteTurnEvents(db, line + ":" + msg["id"])
        if events.recorded():
            return
        message = incoming(line, msg)
        if message is not None:
            orders = SqlOrders(db, line + ":" + message.sender)
            process_turn(
                message, orders, events, gateway,
                lambda audio: gateway.transcribe(audio), interpret,
            )
