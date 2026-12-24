"""Compatibility entry points for previous order module callers."""

from .application.orders import apply_intent
from .domain.commands import Intent
from .infrastructure.order_sql import Connection, SqlOrders
from .infrastructure.sqlite import migrate

__all__ = ["migrate", "order"]


def order(db: Connection, chat: str, intent: Intent) -> str:
    return apply_intent(SqlOrders(db, chat), intent)
