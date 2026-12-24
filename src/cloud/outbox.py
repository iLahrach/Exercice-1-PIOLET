"""PostgreSQL operations for durable WhatsApp receipt and task processing."""

import json
from typing import Any
from uuid import UUID, uuid4

from .db import Database


class Outbox:
    def __init__(self, db: Database):
        self.db = db

    def admit(self, event: str, channel: str, body: dict[str, Any]) -> None:
        # Serialize admission so sequence order agrees with commit order.
        self.db.execute("SELECT pg_advisory_xact_lock(hashtextextended(?,0))", (channel,))
        self.db.execute(
            """INSERT INTO outbox(token,event,channel,body) VALUES(?,?,?,?::jsonb)
               ON CONFLICT(event) DO NOTHING""",
            (uuid4(), event, channel, json.dumps(body)),
        )

    def next_publication(self) -> tuple[UUID, int] | None:
        # Only schedule conversation heads. Recover lost tasks after 15 minutes
        # and stop after three publication cycles for operator review.
        return self.db.execute("""SELECT token,attempts FROM outbox o WHERE finished IS NULL
            AND attempts<3 AND (published IS NULL OR published<now()-interval '15 minutes')
            AND NOT EXISTS (SELECT FROM outbox prev WHERE prev.channel=o.channel
              AND prev.seq<o.seq AND prev.finished IS NULL)
            ORDER BY seq LIMIT 1 FOR UPDATE SKIP LOCKED""").fetchone()

    def mark_published(self, token: UUID) -> None:
        self.db.execute(
            "UPDATE outbox SET published=now(),attempts=attempts+1 WHERE token=?", (token,)
        )

    def stalled(self) -> int:
        return self.db.execute("""SELECT count(*) FROM outbox WHERE finished IS NULL
                                  AND created<now()-interval '10 minutes'""").fetchone()[0]

    def lock_head(self, token: UUID) -> tuple[str, dict[str, Any]] | None:
        row = self.db.execute(
            "SELECT channel FROM outbox WHERE token=? AND finished IS NULL", (token,)
        ).fetchone()
        if not row:
            return None
        # Keep the session lock through commits and delivery until the connection closes.
        self.db.execute("SELECT pg_advisory_lock(hashtextextended(?,1))", (row[0],))
        return self.db.execute(
            """SELECT event,body FROM outbox o WHERE token=? AND finished IS NULL
            AND NOT EXISTS (SELECT FROM outbox prev WHERE prev.channel=o.channel
            AND prev.seq<o.seq AND prev.finished IS NULL)""",
            (token,),
        ).fetchone()

    def finish(self, token: UUID) -> None:
        self.db.execute("UPDATE outbox SET finished=now(),body=NULL WHERE token=?", (token,))
