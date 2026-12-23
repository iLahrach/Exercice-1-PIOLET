"""Normalize WhatsApp messages accepted by the order conversation."""

from typing import Any

from piolet.application.turns import IncomingMessage


def incoming(line: str, message: dict[str, Any]) -> IncomingMessage | None:
    sender, kind = message["from"], message["type"]
    if kind == "text":
        return IncomingMessage(line, sender, text=message["text"]["body"])
    if kind == "audio":
        return IncomingMessage(line, sender, audio_id=message["audio"]["id"])
    return None
