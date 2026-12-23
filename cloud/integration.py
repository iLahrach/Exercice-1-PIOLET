"""Isolated integration tests. Run only using scripts/check_postgres.py."""

import base64
import hmac
import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import uuid4

import psycopg
from fastapi.testclient import TestClient

from cloud import api, pipeline, transport
from cloud.db import DOMAINS, connect, migrate


def restricted(prefix):
    @contextmanager
    def role(domain):
        with connect(domain) as db:
            db.conn.execute(
                psycopg.sql.SQL("SET ROLE {}").format(
                    psycopg.sql.Identifier(prefix + "_" + domain)
                )
            )
            yield db

    return role


class Cloud(unittest.TestCase):
    def setUp(self):
        for domain in DOMAINS:
            assert os.environ[domain.upper() + "_DSN"].startswith(
                "postgresql://tester:"
            ) and not os.getenv("SQL_CONNECTION")
            migrate(domain)
            migrate(domain)
            with connect(domain) as db:
                db.conn.execute(Path("cloud/grants.sql").read_text())

        self.enterContext(patch.object(pipeline, "connect", restricted("inbox")))
        self.enterContext(
            patch.dict(
                os.environ,
                WHATSAPP_PHONE_NUMBER_ID="10001",
                META_APP_SECRET="fixture",
            )
        )
        self.gateway = Mock()
        self.gateway.send.return_value = "ack-" + uuid4().hex
        self.tasks = []

    def send(self, line, msg):
        payload = {
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "metadata": {"phone_number_id": line},
                                "messages": [msg],
                            }
                        }
                    ]
                }
            ]
        }
        raw = json.dumps(payload).encode()
        headers = {
            "X-Hub-Signature-256": "sha256="
            + hmac.digest(b"fixture", raw, "sha256").hex()
        }
        client = TestClient(api.webhook)
        self.assertEqual(client.post("/webhook", content=raw).status_code, 403)
        self.assertEqual(
            client.post("/webhook", content=raw, headers=headers).status_code, 200
        )

    def run_task(self, domain):
        self.tasks.clear()
        with patch.object(pipeline, "connect", restricted("publish")):
            pipeline.publish(domain, lambda d, t, a: self.tasks.append(t))
        self.assertEqual(len(self.tasks), 1)
        with (
            patch.object(pipeline, "connect", restricted("work")),
            ThreadPoolExecutor(2) as pool,
        ):
            list(
                pool.map(
                    lambda _: pipeline.work(domain, self.tasks[0], self.gateway),
                    range(2),
                )
            )

    def test_orders(self):
        msg = {"from": "100", "id": "o1", "type": "audio", "audio": {"id": "a"}}
        self.gateway.transcribe.return_value = (
            "Il me faut cinq plaques hydrofuges grand format."
        )
        self.send("10001", msg)
        self.send("10001", msg)
        self.send(
            "10001",
            dict(msg, id="o2", type="text", text={"body": "Je valide le devis 1"}),
        )
        self.run_task("orders")
        self.assertIn("74,00", self.gateway.send.call_args.args[2])
        self.run_task("orders")
        self.assertEqual(self.gateway.send.call_count, 2)
        with connect("orders") as db:
            self.assertEqual(db.execute("SELECT count(*) FROM sales").fetchone()[0], 1)
            self.assertEqual(
                db.execute("SELECT n FROM stock WHERE sku='HYD'").fetchone()[0], 7
            )
            self.assertEqual(
                db.execute("SELECT count(body) FROM outbox").fetchone()[0], 0
            )

    def test_publisher_rollback_and_recovery(self):
        self.send(
            "10001",
            {"from": "300", "id": "x", "type": "text", "text": {"body": "Catalogue"}},
        )

        def outage(*args):
            raise TimeoutError

        with (
            patch.object(pipeline, "connect", restricted("publish")),
            self.assertRaises(TimeoutError),
        ):
            pipeline.publish("orders", outage)
        with connect("orders") as db:
            self.assertEqual(
                db.execute(
                    "SELECT published,attempts FROM outbox WHERE event='10001:x'"
                ).fetchone(),
                (None, 0),
            )
        self.run_task("orders")
        self.gateway.send.assert_called_once()

    def test_role_isolation(self):
        for role in ("inbox", "publish"):
            with restricted(role)("orders") as db:
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    db.execute("SELECT * FROM sales")
                with self.assertRaises(psycopg.errors.InsufficientPrivilege):
                    db.execute("SELECT body FROM outbox")

    def test_uncertain(self):
        self.send(
            "10001",
            {"from": "200", "id": "z", "type": "text", "text": {"body": "Catalogue"}},
        )
        self.gateway.send.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.run_task("orders")
        with patch.object(pipeline, "connect", restricted("work")):
            pipeline.work("orders", self.tasks[0], self.gateway)
        self.assertEqual(self.gateway.send.call_count, 1)
        with connect("orders") as db:
            self.assertEqual(
                db.execute("SELECT state FROM events WHERE id='10001:z'").fetchone()[0],
                "uncertain",
            )


class Transport(unittest.TestCase):
    def test_task_contains_only_reference_and_correct_audience(self):
        token = uuid4()
        settings = {
            "QUEUE_ROOT": "projects/example/locations/europe-west1",
            "ORDERS_URL": "https://orders.example",
            "ORDERS_CALLER": "caller@example.org",
        }
        with (
            patch.dict(os.environ, **settings),
            patch.object(transport, "session") as session,
        ):
            session.return_value.post.return_value.status_code = 409
            transport.enqueue("orders", token, 0)
            call = session.return_value.post.call_args
            task = call.kwargs["json"]["task"]
            req = task["httpRequest"]
            self.assertTrue(
                task["name"].endswith("piolet-orders/tasks/t-" + str(token) + "-0")
            )
            self.assertEqual(
                json.loads(base64.b64decode(req["body"])), {"token": str(token)}
            )
            self.assertEqual(req["oidcToken"]["audience"], settings["ORDERS_URL"])
            self.assertEqual(req["url"], settings["ORDERS_URL"] + "/work")

    def test_scheduler_failures(self):
        with patch.object(pipeline, "publish", side_effect=TimeoutError) as publish:
            self.assertEqual(
                TestClient(api.publisher).post("/publish").status_code, 503
            )
            self.assertEqual(publish.call_count, 1)
