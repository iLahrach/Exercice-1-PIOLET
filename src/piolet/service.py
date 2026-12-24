"""Compose the inline standalone turn with SQLite and provider adapters."""

from pathlib import Path
from typing import Any

from .application.turns import Interpreter, Messaging, Transcriber, process_turn
from .infrastructure.order_sql import SqlOrders
from .infrastructure.sqlite import SQLiteTurnEvents, connect, setup
from .infrastructure.voice import TranscribingGateway
from .intent import interpret
from .interfaces.messages import incoming

__all__ = ["handle", "setup"]


def handle(
    path: Path, cfg: dict[str, str], line: str, msg: dict[str, Any], gateway: TranscribingGateway
) -> None:
    handle_message(
        path,
        cfg,
        line,
        msg,
        gateway,
        transcribe=lambda audio: gateway.transcribe(audio),
        interpreter=interpret,
    )


def handle_message(
    path: Path,
    cfg: dict[str, str],
    line: str,
    msg: dict[str, Any],
    gateway: Messaging,
    *,
    transcribe: Transcriber,
    interpreter: Interpreter,
) -> None:
    if not line or line != cfg["shop"]:
        return
    with connect(path) as db:
        events = SQLiteTurnEvents(db, line + ":" + msg["id"])
        if events.recorded():
            return
        message = incoming(line, msg)
        if message is not None:
            orders = SqlOrders(db, line + ":" + message.sender)
            process_turn(
                message,
                orders,
                events,
                gateway,
                transcribe,
                interpreter,
            )
