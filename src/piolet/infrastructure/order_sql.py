"""SQL order storage shared by SQLite and PostgreSQL."""

from collections.abc import Sequence
from typing import Any, Protocol

from piolet.application.order_store import HistoryEntry
from piolet.domain.quotations import Draft, Quotation, Quote, QuoteState


class Cursor(Protocol):
    @property
    def rowcount(self) -> int: ...
    def fetchone(self) -> Any: ...
    def fetchall(self) -> list[Any]: ...


class Connection(Protocol):
    def execute(self, sql: str, args: Sequence[Any] = (), /) -> Cursor: ...


class SqlOrders:
    """Conversation-scoped storage. The caller owns the transaction."""

    def __init__(self, db: Connection, chat: str):
        self.db = db
        self.chat = chat

    def current_quote(self) -> Quote | None:
        row = self.db.execute(
            "SELECT version,sku,n,state FROM quotes WHERE chat=?", (self.chat,)
        ).fetchone()
        return Quote(*row) if row else None

    def set_quote_state(self, quote: Quote, state: QuoteState) -> None:
        self.db.execute("UPDATE quotes SET state=? WHERE chat=?", (state, self.chat))
        self.db.execute(
            "UPDATE history SET state=? WHERE chat=? AND version=?",
            (state, self.chat, quote.version),
        )

    def active_draft(self, now: float) -> Draft | None:
        row = self.db.execute(
            "SELECT product,qty,area FROM drafts WHERE chat=? AND expires>?",
            (self.chat, now),
        ).fetchone()
        return Draft(row[0], row[1], bool(row[2])) if row else None

    def clear_draft(self) -> bool:
        return bool(self.db.execute("DELETE FROM drafts WHERE chat=?", (self.chat,)).rowcount)

    def save_draft(self, draft: Draft, expires: int) -> None:
        self.db.execute(
            "INSERT INTO drafts VALUES(?,?,?,?,?)",
            (self.chat, draft.product, draft.quantity, draft.area, expires),
        )

    def save_quote(self, quotation: Quotation) -> None:
        quote = quotation.quote
        values = (self.chat, quote.version, quote.sku, quote.count, quote.state)
        self.db.execute(
            """INSERT INTO quotes VALUES(?,?,?,?,?) ON CONFLICT(chat) DO UPDATE SET
               version=excluded.version,sku=excluded.sku,n=excluded.n,state=excluded.state""",
            values,
        )
        self.db.execute(
            "INSERT INTO history VALUES(?,?,?,?,?,?)",
            (*values[:4], quotation.total_cents, quote.state),
        )

    def stock(self, sku: str) -> int:
        return self.db.execute("SELECT n FROM stock WHERE sku=?", (sku,)).fetchone()[0]

    def reserve_stock(self, quote: Quote) -> bool:
        return bool(
            self.db.execute(
                "UPDATE stock SET n=n-? WHERE sku=? AND n>=?",
                (quote.count, quote.sku, quote.count),
            ).rowcount
        )

    def record_sale(self, quote: Quote) -> None:
        self.db.execute(
            """INSERT INTO sales SELECT chat,version,sku,n,cents
                                 FROM history WHERE chat=? AND version=?""",
            (self.chat, quote.version),
        )

    def quote_history(self, number: int | None) -> list[HistoryEntry]:
        rows = self.db.execute(
            """SELECT version,sku,n,cents,state FROM history
               WHERE chat=? AND (CAST(? AS INTEGER) IS NULL OR version=?)
               ORDER BY version DESC LIMIT 10""",
            (self.chat, number, number),
        ).fetchall()
        return [
            HistoryEntry(Quote(version, sku, count, state), cents)
            for version, sku, count, cents, state in rows
        ]
