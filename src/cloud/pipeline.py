"""Durable receipt, publication and domain-specific consumers."""

import json
from functools import partial
from uuid import UUID

from piolet.application.interpretation import interpret as resolve_intent
from piolet.application.turns import Messaging, Transcriber, process_turn
from piolet.infrastructure.groq import propose
from piolet.infrastructure.meta import Gateway
from piolet.infrastructure.order_sql import SqlOrders
from piolet.infrastructure.turn_sql import SqlTurnEvents
from piolet.infrastructure.voice import TranscribingGateway, transcribe
from piolet.interfaces.messages import incoming, message_batches, supported

from . import transport
from .config import routing
from .db import Database, connect
from .outbox import Outbox

interpret = partial(resolve_intent, provider=propose)


def ingest(payload):
    routes = routing()
    for batch in message_batches(payload):
        line = batch.line
        if line is None:
            continue
        domain = routes.get(line)
        if not domain:
            continue
        with connect(domain) as db, db:
            outbox = Outbox(db)
            for msg in batch.messages:
                if supported(msg["type"]):
                    outbox.admit(
                        line + ":" + msg["id"],
                        line + ":" + msg["from"],
                        {"line": line, "msg": msg},
                    )


def publish(domain, submit=transport.enqueue):
    with connect(domain) as db:
        outbox = Outbox(db)
        for _ in range(12):
            with db:
                row = outbox.next_publication()
                if not row:
                    break
                token, attempt = row
                submit(domain, token, attempt)
                outbox.mark_published(token)
        return outbox.stalled()


def shop(
    db: Database,
    events: SqlTurnEvents,
    line: str,
    msg: dict,
    gateway: Messaging,
    transcriber: Transcriber,
) -> None:
    message = incoming(line, msg)
    if message is None:
        raise ValueError("Unsupported admitted message")
    orders = SqlOrders(db, line + ":" + message.sender)
    process_turn(message, orders, events, gateway, transcriber, interpret)


def work(domain: str, token: UUID, gateway: TranscribingGateway | None = None) -> None:
    with connect(domain) as db:
        outbox = Outbox(db)
        row = outbox.lock_head(token)
        if not row:
            return
        event, body = row
        if routing().get(body["line"]) != domain:
            raise ValueError("Line changed")
        events = SqlTurnEvents(db, event)
        prior = events.state()
        if prior == "sending":
            # A crash may have happened after Meta accepted the request.
            events.set_delivery("uncertain")
            print(
                json.dumps({"event": "delivery_error", "severity": "ERROR", "domain": domain}),
                flush=True,
            )
        elif prior is None or prior == "queued":
            messaging = Gateway() if gateway is None else gateway
            speech = transcribe if gateway is None else gateway.transcribe
            shop(db, events, body["line"], body["msg"], messaging, speech)
        outbox.finish(token)
