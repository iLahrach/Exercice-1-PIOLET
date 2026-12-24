"""Shared assertions for the SQLite and PostgreSQL turn storage contracts."""

from decimal import Decimal

from piolet.application.turns import TurnEvents
from piolet.domain.quotations import Quote, Quotation
from piolet.infrastructure.order_sql import Connection, SqlOrders


def check_turn_storage(case, db: Connection, events: TurnEvents, observe) -> None:
    orders = SqlOrders(db, "storage-contract-chat")
    quote = Quote(1, "STD", 2, "open")
    quotation = Quotation(quote, 920, Decimal("6"))

    with case.assertRaisesRegex(RuntimeError, "synthetic rollback"):
        with events.transaction():
            case.assertTrue(events.claim())
            orders.save_quote(quotation)
            events.stage_reply("synthetic reply")
            raise RuntimeError("synthetic rollback")
    case.assertEqual(observe(), (None, None))

    with events.transaction():
        case.assertTrue(events.claim())
        orders.save_quote(quotation)
        events.stage_reply("synthetic reply")
    case.assertEqual(observe(), (quote, ("sending", "synthetic reply")))

    events.set_delivery("uncertain")
    case.assertEqual(observe(), (quote, ("uncertain", "synthetic reply")))


def observe_turn(db: Connection, event_id: str):
    return (
        SqlOrders(db, "storage-contract-chat").current_quote(),
        db.execute("SELECT state,reply FROM events WHERE id=?", (event_id,)).fetchone(),
    )
