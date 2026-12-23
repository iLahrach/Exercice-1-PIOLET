"""Durable receipt, publication and domain-specific consumers."""

import json
import os
import time
from uuid import uuid4

from piolet.infrastructure.voice import Gateway
from piolet.intent import interpret
from piolet.orders import order

from . import transport
from .db import connect


def routing():
    line = os.environ["WHATSAPP_PHONE_NUMBER_ID"]
    if not line.isdigit():
        raise ValueError("Missing WhatsApp line")
    return {line: "orders"}


def queue(db, event, channel, body):
    db.execute(
        """INSERT INTO outbox(token,event,channel,body) VALUES(?,?,?,?::jsonb)
                 ON CONFLICT(event) DO NOTHING""",
        (uuid4(), event, channel, json.dumps(body)),
    )


def ingest(payload):
    routes = routing()
    for entry in payload.get("entry", []):
        for change in entry["changes"]:
            value = change["value"]
            line = value.get("metadata", {}).get("phone_number_id")
            domain = routes.get(line)
            if not domain:
                continue
            with connect(domain) as db, db:
                for msg in value.get("messages", []):
                    if msg["type"] not in (("text", "audio")):
                        continue
                    channel = line + ":" + msg["from"]
                    # Serialize admission so sequence order agrees with commit order.
                    db.execute(
                        "SELECT pg_advisory_xact_lock(hashtextextended(?,0))",
                        (channel,),
                    )
                    queue(
                        db, line + ":" + msg["id"], channel, {"line": line, "msg": msg}
                    )


def publish(domain, submit=transport.enqueue):
    # Only the head of each conversation may be scheduled. Recover lost tasks
    # after 15 minutes. Stop after three publication cycles for operator review.
    with connect(domain) as db:
        for _ in range(12):
            with db:
                row = db.execute("""SELECT token,attempts FROM outbox o WHERE finished IS NULL
                    AND attempts<3 AND (published IS NULL OR published<now()-interval '15 minutes')
                    AND NOT EXISTS (SELECT FROM outbox prev WHERE prev.channel=o.channel
                      AND prev.seq<o.seq AND prev.finished IS NULL)
                    ORDER BY seq LIMIT 1 FOR UPDATE SKIP LOCKED""").fetchone()
                if not row:
                    break
                token, attempt = row
                submit(domain, token, attempt)
                db.execute(
                    "UPDATE outbox SET published=now(),attempts=attempts+1 WHERE token=?",
                    (token,),
                )
        return db.execute("""SELECT count(*) FROM outbox WHERE finished IS NULL
                           AND created<now()-interval '10 minutes'""").fetchone()[0]


def shop(db, event, line, msg, gateway):
    chat = line + ":" + msg["from"]
    text = (
        msg["text"]["body"]
        if msg["type"] == "text"
        else gateway.transcribe(gateway.download(msg["audio"]["id"]))
    )
    pending = db.execute(
        "SELECT product FROM drafts WHERE chat=? AND expires>?", (chat, time.time())
    ).fetchone()
    intent = (
        interpret(text, awaiting_format=bool(pending and pending[0] == "wet"))
        if text is not None
        else None
    )
    with db:
        db.execute("INSERT INTO events VALUES(?,'ignored',NULL)", (event,))
        if not intent:
            return
        reply = order(db, chat, intent)
        db.execute(
            "UPDATE events SET state='sending',reply=? WHERE id=?", (reply, event)
        )
    try:
        gateway.send(line, msg["from"], reply, None)
    except Exception:
        db.execute("UPDATE events SET state='uncertain' WHERE id=?", (event,))
        raise
    db.execute("UPDATE events SET state='accepted' WHERE id=?", (event,))


def work(domain, token, gateway=None):
    with connect(domain) as db:
        # Session lock spans commits and the network call. Closing the connection
        # releases it even when the process dies.
        row = db.execute(
            "SELECT channel FROM outbox WHERE token=? AND finished IS NULL", (token,)
        ).fetchone()
        if not row:
            return
        key = row[0]
        db.execute("SELECT pg_advisory_lock(hashtextextended(?,1))", (key,))
        row = db.execute(
            """SELECT event,body FROM outbox o WHERE token=? AND finished IS NULL
            AND NOT EXISTS (SELECT FROM outbox prev WHERE prev.channel=o.channel
            AND prev.seq<o.seq AND prev.finished IS NULL)""",
            (token,),
        ).fetchone()
        if not row:
            return
        event, body = row
        if routing().get(body["line"]) != domain:
            raise ValueError("Line changed")
        prior = db.execute("SELECT state FROM events WHERE id=?", (event,)).fetchone()
        if prior and prior[0] == "sending":
            # A crash may have happened after Meta accepted the request.
            db.execute("UPDATE events SET state='uncertain' WHERE id=?", (event,))
            print(
                json.dumps(
                    {"event": "delivery_error", "severity": "ERROR", "domain": domain}
                ),
                flush=True,
            )
        elif not prior or prior[0] == "queued":
            shop(db, event, body["line"], body["msg"], gateway or Gateway())
        db.execute("UPDATE outbox SET finished=now(),body=NULL WHERE token=?", (token,))
