"""Normalize WhatsApp messages accepted by the order conversation."""

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from piolet.application.turns import IncomingMessage


@dataclass(frozen=True)
class MessageBatch:
    line: str | None
    value: dict[str, Any]

    @property
    def messages(self) -> list[dict[str, Any]]:
        return self.value.get("messages", [])


def message_batches(payload: dict[str, Any]) -> Iterator[MessageBatch]:
    """Decode changes lazily so a later malformed change cannot undo earlier work."""
    for entry in payload.get("entry", []):
        for change in entry["changes"]:
            value = change["value"]
            yield MessageBatch(value.get("metadata", {}).get("phone_number_id"), value)


def supported(kind: str) -> bool:
    return kind in ("text", "audio")


def incoming(line: str, message: dict[str, Any]) -> IncomingMessage | None:
    sender, kind = message["from"], message["type"]
    if kind == "text":
        return IncomingMessage(line, sender, text=message["text"]["body"])
    if kind == "audio":
        return IncomingMessage(line, sender, audio_id=message["audio"]["id"])
    return None
