"""Run these PostgreSQL integration tests only via scripts/check_postgres.py."""

import hmac
import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import Mock, patch
from urllib.parse import urlsplit

from fastapi.testclient import TestClient

from cloud import api, pipeline
from cloud.db import connect
from piolet.infrastructure.turn_sql import SqlTurnEvents
from tests.fixtures.postgres import restricted
from tests.fixtures.turn_storage import check_turn_storage, observe_turn


def message(event, text, sender="buyer-a"):
    return {"id": event, "from": sender, "type": "text", "text": {"body": text}}


def change(*messages):
    return {"value": {"metadata": {"phone_number_id": "10001"}, "messages": messages}}


class PostgresTurns(unittest.TestCase):
    def setUp(self):
        dsn = urlsplit(os.environ.get("ORDERS_DSN", ""))
        if (
            os.environ.get("PIOLET_TEST_POSTGRES") != "1"
            or os.getenv("SQL_CONNECTION")
            or (dsn.username, dsn.hostname, dsn.path) != ("tester", "127.0.0.1", "/orders")
        ):
            self.skipTest("requires the ephemeral scripts/check_postgres.py cluster")
        self.enterContext(
            patch.dict(
                os.environ,
                {"WHATSAPP_PHONE_NUMBER_ID": "10001", "META_APP_SECRET": "fixture"},
            )
        )
        self.gateway = Mock()

    def query(self, sql, args=()):
        with connect("orders") as db:
            return db.execute(sql, args).fetchall()

    def ingest(self, *changes):
        with patch.object(pipeline, "connect", restricted("inbox")):
            pipeline.ingest({"entry": [{"changes": changes}]})

    def token(self, event):
        return self.query("SELECT token FROM outbox WHERE event=?", ("10001:" + event,))[0][0]

    def run_work(self, event, gateway=None):
        token = self.token(event)
        with patch.object(pipeline, "connect", restricted("work")):
            pipeline.work("orders", token, gateway or self.gateway)

    def test_turn_storage_contract(self):
        event = "storage-contract-event"

        def observe():
            with connect("orders") as db:
                return observe_turn(db, event)

        with restricted("work")("orders") as db:
            check_turn_storage(self, db, SqlTurnEvents(db, event), observe)

    def test_later_bad_change_preserves_prior_commit_and_replay_deduplicates(self):
        good = change(message("batch-first", "Catalogue"))
        bad = change(message("batch-rolled-back", "Catalogue"), {"id": "missing-type"})
        with (
            patch.object(pipeline, "connect", restricted("inbox")),
            TestClient(api.webhook) as client,
        ):
            for _ in range(2):
                raw = json.dumps({"entry": [{"changes": [good, bad]}]}).encode()
                signature = hmac.digest(b"fixture", raw, "sha256").hex()
                response = client.post(
                    "/webhook", content=raw, headers={"X-Hub-Signature-256": "sha256=" + signature}
                )
                self.assertEqual(
                    (response.status_code, response.json()), (503, {"detail": "Receipt failed"})
                )
        self.assertEqual(
            self.query("SELECT event FROM outbox WHERE event LIKE ?", ("10001:batch-%",)),
            [("10001:batch-first",)],
        )
        self.run_work("batch-first")

    def test_interrupted_delivery_is_closed_without_repeating_send(self):
        class Interrupted(BaseException):
            pass

        msg = message("interrupted", "Catalogue", "interrupted-buyer")
        self.ingest(change(msg, msg))
        self.gateway.send.side_effect = Interrupted
        with self.assertRaises(Interrupted):
            self.run_work("interrupted")
        self.assertEqual(
            self.query("SELECT state FROM events WHERE id='10001:interrupted'"), [("sending",)]
        )
        self.assertEqual(
            self.query(
                "SELECT finished IS NULL,body IS NOT NULL FROM outbox "
                "WHERE event='10001:interrupted'"
            ),
            [(True, True)],
        )
        with patch("builtins.print"):
            self.run_work("interrupted")
        self.gateway.send.assert_called_once()
        self.assertEqual(
            self.query("SELECT state FROM events WHERE id='10001:interrupted'"), [("uncertain",)]
        )
        self.assertEqual(
            self.query(
                "SELECT finished IS NOT NULL,body IS NULL FROM outbox "
                "WHERE event='10001:interrupted'"
            ),
            [(True, True)],
        )

    def test_exhausted_head_blocks_publication_and_processing_of_next_turn(self):
        sender = "stalled-buyer"
        self.ingest(
            change(
                message("stalled-head", "Catalogue", sender),
                message("stalled-next", "Catalogue", sender),
            )
        )
        self.query(
            "UPDATE outbox SET attempts=3, created=now()-interval '11 minutes' "
            "WHERE event='10001:stalled-head' RETURNING token"
        )
        submit = Mock()
        next_token = self.token("stalled-next")
        with patch.object(pipeline, "connect", restricted("publish")):
            self.assertGreaterEqual(pipeline.publish("orders", submit), 1)
        self.assertNotIn(next_token, [call.args[1] for call in submit.call_args_list])
        self.run_work("stalled-next")
        self.gateway.send.assert_not_called()
        self.assertEqual(
            self.query(
                "SELECT attempts,finished IS NULL,body IS NOT NULL FROM outbox "
                "WHERE event IN ('10001:stalled-head','10001:stalled-next') ORDER BY seq"
            ),
            [(3, True, True), (0, True, True)],
        )

    def test_distinct_conversations_competing_for_last_plate_commit_one_sale(self):
        self.query("UPDATE stock SET n=1 WHERE sku='MINI' RETURNING n")
        for buyer in ("race-a", "race-b"):
            self.ingest(
                change(
                    message(buyer + "-quote", "1 MINI", buyer),
                    message(buyer + "-confirm", "Je valide le devis 1", buyer),
                )
            )
            self.run_work(buyer + "-quote")

        gateways = (Mock(), Mock())
        tokens = [self.token(buyer + "-confirm") for buyer in ("race-a", "race-b")]
        ready = Barrier(2, timeout=10)
        interpret = pipeline.interpret

        def interpret_together(*args, **kwargs):
            intent = interpret(*args, **kwargs)
            ready.wait()
            return intent

        with (
            patch.object(pipeline, "connect", restricted("work")),
            patch.object(pipeline, "interpret", side_effect=interpret_together),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            futures = [
                pool.submit(pipeline.work, "orders", token, gateway)
                for token, gateway in zip(tokens, gateways, strict=True)
            ]
            for future in futures:
                future.result(timeout=15)
        for gateway in gateways:
            gateway.send.assert_called_once()
        self.assertEqual(self.query("SELECT n FROM stock WHERE sku='MINI'"), [(0,)])
        self.assertEqual(
            self.query("SELECT n,cents FROM sales WHERE chat IN ('10001:race-a','10001:race-b')"),
            [(1, 890)],
        )
        self.assertEqual(
            self.query(
                "SELECT state FROM history WHERE chat IN ('10001:race-a','10001:race-b') "
                "ORDER BY state"
            ),
            [("expired",), ("sold",)],
        )
