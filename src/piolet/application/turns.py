"""Process text and voice through the same conversation use cases."""

import time
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Literal, Protocol

from piolet.domain.commands import Intent

from .order_store import OrderStore
from .orders import apply_intent


@dataclass(frozen=True)
class IncomingMessage:
    line: str
    sender: str
    text: str | None = None
    audio_id: str | None = None


class Messaging(Protocol):
    def download(self, media_id: str, /) -> bytes: ...
    def send(self, line: str, sender: str, reply: str, pdf: None, /) -> object: ...


class Transcriber(Protocol):
    def __call__(self, audio: bytes, /) -> str | None: ...


class Interpreter(Protocol):
    def __call__(self, text: str, awaiting_format: bool, /) -> Intent: ...


DeliveryState = Literal["accepted", "uncertain"]


class TurnEvents(Protocol):
    def transaction(self) -> AbstractContextManager[object]: ...
    def claim(self) -> bool: ...
    def stage_reply(self, reply: str) -> None: ...
    def set_delivery(self, state: DeliveryState) -> None: ...


def process_turn(
    message: IncomingMessage,
    orders: OrderStore,
    events: TurnEvents,
    messaging: Messaging,
    transcribe: Transcriber,
    interpret: Interpreter,
) -> None:
    """Resolve inference before the write transaction and deliver only after commit."""
    text = message.text
    if message.audio_id is not None:
        text = transcribe(messaging.download(message.audio_id))

    intent = None
    if text is not None:
        draft = orders.active_draft(time.time())
        intent = interpret(text, bool(draft and draft.awaits_format))

    with events.transaction():
        if not events.claim() or intent is None:
            return
        reply = apply_intent(orders, intent)
        events.stage_reply(reply)

    try:
        messaging.send(message.line, message.sender, reply, None)
    except Exception:
        events.set_delivery("uncertain")
        raise
    events.set_delivery("accepted")
