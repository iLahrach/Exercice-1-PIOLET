"""SQL event journal for a conversation turn."""

from contextlib import AbstractContextManager
from typing import Literal, Protocol

from .order_sql import Connection

DeliveryState = Literal["accepted", "uncertain"]


class TransactionConnection(Connection, Protocol):
    def __enter__(self) -> object: ...
    def __exit__(self, *exc: object) -> bool | None: ...


class SqlTurnEvents:
    """Event writes on a connection using explicit turn transactions."""

    def __init__(self, db: TransactionConnection, event: str):
        self.db = db
        self.event = event

    def transaction(self) -> AbstractContextManager[object]:
        return self.db

    def claim(self) -> bool:
        self.db.execute("INSERT INTO events VALUES(?,'ignored',NULL)", (self.event,))
        return True

    def stage_reply(self, reply: str) -> None:
        self.db.execute(
            "UPDATE events SET state='sending',reply=? WHERE id=?", (reply, self.event)
        )

    def set_delivery(self, state: DeliveryState) -> None:
        self.db.execute("UPDATE events SET state=? WHERE id=?", (state, self.event))
