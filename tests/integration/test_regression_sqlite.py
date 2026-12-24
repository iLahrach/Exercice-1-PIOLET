"""Integration tests for standalone turns against a temporary SQLite database."""

import os
import sqlite3
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Barrier
from unittest.mock import Mock, patch

from piolet import service
from piolet.infrastructure.sqlite import SQLiteTurnEvents, connect, setup
from tests.fixtures.turn_storage import check_turn_storage, observe_turn


class Interrupted(BaseException):
    """Simulate a process interruption after committing the order."""


class SQLiteTurns(unittest.TestCase):
    def setUp(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.path = home / "orders.db"
        self.gateway = Mock()
        self.enterContext(patch.dict(os.environ, clear=True))
        setup(self.path)

    def turn(self, event, text, sender="buyer-a", gateway=None):
        service.handle(
            self.path,
            {"shop": "1000"},
            "1000",
            {"id": event, "from": sender, "type": "text", "text": {"body": text}},
            self.gateway if gateway is None else gateway,
        )

    def sql(self, query):
        with closing(sqlite3.connect(self.path)) as db, db:
            return db.execute(query).fetchall()

    def test_turn_storage_contract(self):
        event = "storage-contract-event"

        def observe():
            with connect(self.path) as db:
                return observe_turn(db, event)

        with connect(self.path) as db:
            check_turn_storage(self, db, SQLiteTurnEvents(db, event), observe)

    def test_invalid_quantity_preserves_open_quote_and_rounds_valid_area(self):
        self.turn("quote", "7 m2 STD")
        self.assertIn("27,60 €", self.gateway.send.call_args.args[2])
        for event, text in enumerate(("0 STD", "1,5 STD", "-1 STD", "2 STD et 3 HYD")):
            with self.subTest(text=text):
                self.turn(f"invalid-{event}", text)
                self.assertEqual(
                    self.sql("SELECT version,n,state FROM quotes"), [(1, 3, "open")]
                )
        self.assertEqual(self.sql("SELECT cents FROM history"), [(2760,)])
        self.assertEqual(self.sql("SELECT n FROM stock WHERE sku='STD'"), [(40,)])
        self.assertEqual(self.sql("SELECT * FROM sales"), [])

    def test_unavailable_replacement_revokes_old_quote_and_cancel_revokes_new_one(self):
        self.turn("quote", "3 STD")
        self.turn("unavailable", "41 STD")
        self.turn("old-confirmation", "Je valide le devis 1")
        self.assertIn("plus disponible", self.gateway.send.call_args.args[2])
        self.assertEqual(self.sql("SELECT version,state FROM quotes"), [(1, "replaced")])
        self.assertEqual(self.sql("SELECT product,qty FROM drafts"), [("STD", "41")])
        self.turn("replacement", "2")
        self.turn("cancel", "Annuler")
        self.turn("cancelled-confirmation", "Je valide le devis 2")
        self.assertIn("plus disponible", self.gateway.send.call_args.args[2])
        self.assertEqual(
            self.sql("SELECT version,state FROM history ORDER BY version"),
            [(1, "replaced"), (2, "void")],
        )
        self.assertEqual(self.sql("SELECT * FROM sales"), [])
        self.assertEqual(self.sql("SELECT n FROM stock WHERE sku='STD'"), [(40,)])

    def test_sale_write_failure_rolls_back_stock_quote_and_event_then_replay_commits(self):
        self.turn("quote", "2 STD")
        self.sql(
            "CREATE TRIGGER reject_sale BEFORE INSERT ON sales "
            "BEGIN SELECT RAISE(ABORT,'synthetic sale write failure'); END"
        )
        self.gateway.reset_mock()
        with self.assertRaises(sqlite3.IntegrityError):
            self.turn("confirm", "Je valide le devis 1")
        self.gateway.send.assert_not_called()
        self.assertEqual(self.sql("SELECT n FROM stock WHERE sku='STD'"), [(40,)])
        self.assertEqual(self.sql("SELECT state FROM quotes"), [("open",)])
        self.assertEqual(self.sql("SELECT state FROM history"), [("open",)])
        self.assertEqual(self.sql("SELECT * FROM sales"), [])
        self.assertEqual(self.sql("SELECT id FROM events"), [("1000:quote",)])

        self.sql("DROP TRIGGER reject_sale")
        self.turn("confirm", "Je valide le devis 1")
        self.gateway.send.assert_called_once()
        self.assertEqual(self.sql("SELECT n,cents FROM sales"), [(2, 1840)])

    def test_failed_or_interrupted_send_keeps_sale_and_suppresses_replay(self):
        for i, (error, expected) in enumerate(
            ((TimeoutError, "uncertain"), (Interrupted, "sending"))
        ):
            with self.subTest(state=expected):
                sender, event = f"buyer-{i}", f"confirm-{i}"
                self.gateway.send.side_effect = None
                self.turn(f"quote-{i}", "2 STD", sender)
                self.gateway.reset_mock()

                def fail_send(line, target, reply, attachment):
                    self.assertEqual(
                        self.sql(f"SELECT state FROM events WHERE id='1000:{event}'"),
                        [("sending",)],
                    )
                    self.assertEqual(self.sql("SELECT count(*) FROM sales"), [(i + 1,)])
                    raise error("synthetic delivery interruption")

                self.gateway.send.side_effect = fail_send
                with self.assertRaises(error):
                    self.turn(event, "Je valide le devis 1", sender)
                setup(self.path)
                self.turn(event, "Je valide le devis 1", sender)
                self.gateway.send.assert_called_once()
                self.assertEqual(
                    self.sql(f"SELECT state FROM events WHERE id='1000:{event}'"),
                    [(expected,)],
                )
        self.assertEqual(self.sql("SELECT n FROM stock WHERE sku='STD'"), [(36,)])
        self.assertEqual(self.sql("SELECT state FROM quotes"), [("sold",), ("sold",)])

    def confirm_concurrently(self, first, second):
        ready = Barrier(2, timeout=5)
        interpret = service.interpret
        gateways = (Mock(), Mock())

        def interpret_together(*args, **kwargs):
            intent = interpret(*args, **kwargs)
            ready.wait()
            return intent

        with (
            patch.object(service, "interpret", side_effect=interpret_together),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            futures = [
                pool.submit(self.turn, event, "Je valide le devis 1", sender, gateway)
                for (event, sender), gateway in zip((first, second), gateways)
            ]
            for future in futures:
                future.result(timeout=10)
        return gateways

    def test_overlapping_duplicate_confirmation_commits_and_sends_once(self):
        self.turn("quote", "2 STD")
        same_turn = ("confirm", "buyer-a")
        gateways = self.confirm_concurrently(same_turn, same_turn)
        self.assertEqual(sum(gateway.send.call_count for gateway in gateways), 1)
        self.assertEqual(self.sql("SELECT n,cents FROM sales"), [(2, 1840)])
        self.assertEqual(self.sql("SELECT n FROM stock WHERE sku='STD'"), [(38,)])
        self.assertEqual(
            self.sql("SELECT state FROM events WHERE id='1000:confirm'"), [("accepted",)]
        )

    def test_distinct_chats_competing_for_final_stock_have_only_one_sale(self):
        self.sql("UPDATE stock SET n=1 WHERE sku='STD'")
        self.turn("quote-a", "1 STD", "buyer-a")
        self.turn("quote-b", "1 STD", "buyer-b")
        gateways = self.confirm_concurrently(
            ("confirm-a", "buyer-a"), ("confirm-b", "buyer-b")
        )
        for gateway in gateways:
            gateway.send.assert_called_once()
        replies = [gateway.send.call_args.args[2] for gateway in gateways]
        self.assertEqual(sum("confirmée" in reply for reply in replies), 1)
        self.assertEqual(sum("Stock insuffisant" in reply for reply in replies), 1)
        self.assertEqual(self.sql("SELECT n,cents FROM sales"), [(1, 920)])
        self.assertEqual(self.sql("SELECT n FROM stock WHERE sku='STD'"), [(0,)])
        for table in ("quotes", "history"):
            self.assertEqual(
                self.sql(f"SELECT state FROM {table} ORDER BY state"),
                [("expired",), ("sold",)],
            )

    def test_distinct_confirmations_for_same_quote_have_only_one_sale(self):
        self.turn("quote", "2 STD")
        gateways = self.confirm_concurrently(
            ("confirm-a", "buyer-a"), ("confirm-b", "buyer-a")
        )
        for gateway in gateways:
            gateway.send.assert_called_once()
        replies = [gateway.send.call_args.args[2] for gateway in gateways]
        self.assertEqual(sum("confirmée" in reply for reply in replies), 1)
        self.assertEqual(sum("plus disponible" in reply for reply in replies), 1)
        self.assertEqual(self.sql("SELECT n,cents FROM sales"), [(2, 1840)])
        self.assertEqual(self.sql("SELECT n FROM stock WHERE sku='STD'"), [(38,)])
