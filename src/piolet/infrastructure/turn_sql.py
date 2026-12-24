"""SQL event journal for a conversation turn."""

from contextlib import AbstractContextManager
from types import TracebackType
from typing import Protocol

from piolet.application.turns import DeliveryState

from .order_sql import Connection


class TransactionConnection(Connection, Protocol):
    def __enter__(self) -> object: ...
    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
        /,
    ) -> bool | None: ...


class SqlTurnEvents:
    """Event writes on a connection using explicit turn transactions."""

    def __init__(self, db: TransactionConnection, event: str):
        self.db = db
        self.event = event

    def transaction(self) -> AbstractContextManager[object]:
        return self.db

    def state(self) -> str | None:
        row = self.db.execute("SELECT state FROM events WHERE id=?", (self.event,)).fetchone()
        return row[0] if row else None

    def claim(self) -> bool:
        self.db.execute("INSERT INTO events VALUES(?,'ignored',NULL)", (self.event,))
        return True

    def stage_reply(self, reply: str) -> None:
        self.db.execute("UPDATE events SET state='sending',reply=? WHERE id=?", (reply, self.event))

    def set_delivery(self, state: DeliveryState) -> None:
        self.db.execute("UPDATE events SET state=? WHERE id=?", (state, self.event))
