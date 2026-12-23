"""Offline checks for the independent piolet package."""

import hmac
import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock, patch

from fastapi.testclient import TestClient

from piolet.webhook import build


class Webhook(unittest.TestCase):
    def setUp(self):
        self.home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.enterContext(
            patch.dict(
                os.environ,
                clear=True,
                META_APP_SECRET="secret",
                VERIFY_TOKEN="challenge",
                WHATSAPP_PHONE_NUMBER_ID="1000",
            )
        )
        self.gateway = Mock()
        self.gateway.send.return_value = "provider-id"
        self.client = self.enterContext(
            TestClient(build(self.home, lambda: self.gateway))
        )
        self.db = self.enterContext(closing(sqlite3.connect(self.home / "orders.db")))

    def send(self, kind, mid="event", line="1000", signed=True, **fields):
        msg = {"id": mid, "from": "33000000001", "type": kind, **fields}
        value = {"metadata": {"phone_number_id": line}, "messages": [msg]}
        body = json.dumps({"entry": [{"changes": [{"value": value}]}]}).encode()
        signature = "sha256=" + hmac.digest(b"secret", body, "sha256").hex()
        result = self.client.post(
            "/webhook",
            content=body,
            headers={"X-Hub-Signature-256": signature if signed else "invalid"},
        )
        self.assertEqual(result.status_code, 200 if signed else 403)

    def test_boundary(self):
        result = self.client.get(
            "/webhook",
            params={
                "hub.mode": "subscribe",
                "hub.verify_token": "challenge",
                "hub.challenge": "7",
            },
        )
        self.assertEqual(result.text, "7")
        self.assertEqual(self.client.get("/").status_code, 404)
        self.assertEqual(self.client.post("/api/live").status_code, 404)
        self.send("text", signed=False)
        self.send("audio", line="999")
        self.send("document")
        self.assertFalse(self.gateway.mock_calls)
        tables = {
            r[0]
            for r in self.db.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        self.assertIn("stock", tables)
        self.assertFalse(
            tables.intersection(
                {"inbox", "rx", "persons", "deliveries", "clinic_settings"}
            )
        )

    def test_voice_then_text(self):
        self.gateway.transcribe.return_value = (
            "Il me faut cinq plaques hydrofuges grand format."
        )
        self.send("audio", audio={"id": "recording"})
        self.assertIn("74,00", self.gateway.send.call_args.args[2])
        for _ in range(2):
            self.send("text", mid="confirmation", text={"body": "Je valide le devis 1"})
        self.assertEqual(self.gateway.send.call_count, 2)
        self.assertEqual(
            self.db.execute("SELECT n FROM stock WHERE sku='HYD'").fetchone(), (7,)
        )
        self.assertEqual(self.db.execute("SELECT count(*) FROM sales").fetchone(), (1,))
