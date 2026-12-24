"""Offline HTTP, provider adapter and command-line contracts."""

import hmac
import os
import runpy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from uuid import UUID

from fastapi.testclient import TestClient

from cloud import api, pipeline
from piolet import webhook
from piolet.infrastructure.voice import Gateway


class WebhookContracts(unittest.TestCase):
    def setUp(self):
        self.enterContext(
            patch.dict(
                os.environ,
                {
                    "META_APP_SECRET": "fixture",
                    "VERIFY_TOKEN": "challenge",
                    "WHATSAPP_PHONE_NUMBER_ID": "1000",
                },
                clear=True,
            )
        )
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.gateway = Mock()
        self.ingest = self.enterContext(patch.object(pipeline, "ingest"))
        self.clients = {
            "standalone": self.enterContext(TestClient(webhook.build(home, lambda: self.gateway))),
            "cloud": self.enterContext(TestClient(api.webhook)),
        }

    def post(self, client, body, signed_body=None):
        signature = hmac.digest(
            b"fixture", body if signed_body is None else signed_body, "sha256"
        ).hex()
        return client.post(
            "/webhook", content=body, headers={"X-Hub-Signature-256": "sha256=" + signature}
        )

    def test_challenge_is_plain_text_and_requires_mode_and_token(self):
        params = {
            "hub.mode": "subscribe",
            "hub.verify_token": "challenge",
            "hub.challenge": "0042",
        }
        for name, client in self.clients.items():
            with self.subTest(mode=name):
                accepted = client.get("/webhook", params=params)
                self.assertEqual((accepted.status_code, accepted.text), (200, "0042"))
                self.assertEqual(accepted.headers["content-type"], "text/plain; charset=utf-8")
                for key in ("hub.mode", "hub.verify_token"):
                    rejected = client.get("/webhook", params={**params, key: "wrong"})
                    self.assertEqual(
                        (rejected.status_code, rejected.json()), (403, {"detail": "Forbidden"})
                    )

    def test_signature_covers_exact_body_bytes_before_dispatch(self):
        for name, client in self.clients.items():
            with self.subTest(mode=name):
                body = b'{"entry": []}'
                for response in (
                    client.post("/webhook", content=body),
                    self.post(client, body, signed_body=body + b" "),
                ):
                    self.assertEqual(
                        (response.status_code, response.json()), (403, {"detail": "Forbidden"})
                    )
        self.ingest.assert_not_called()
        self.gateway.send.assert_not_called()

    def test_signed_json_response_contracts(self):
        for name, client in self.clients.items():
            with self.subTest(mode=name):
                success = self.post(client, b'{"entry":[]}')
                self.assertEqual((success.status_code, success.json()), (200, {"ok": True}))
                failure = self.post(client, b'{"incomplete":')
                detail = "Receipt failed" if name == "cloud" else "Processing failed"
                self.assertEqual((failure.status_code, failure.json()), (503, {"detail": detail}))
        self.ingest.assert_called_once_with({"entry": []})
        self.gateway.send.assert_not_called()

    def test_dependency_failure_returns_sanitized_503(self):
        self.gateway.send.side_effect = TimeoutError("synthetic provider details")
        self.ingest.side_effect = RuntimeError("synthetic database details")
        body = (
            b'{"entry":[{"changes":[{"value":{"metadata":{"phone_number_id":"1000"},'
            b'"messages":[{"id":"m1","from":"buyer","type":"text",'
            b'"text":{"body":"Catalogue"}}]}}]}]}'
        )
        with self.assertLogs("uvicorn.error", level="ERROR") as logs:
            local = self.post(self.clients["standalone"], body)
        cloud = self.post(self.clients["cloud"], body)
        self.assertEqual((local.status_code, local.json()), (503, {"detail": "Processing failed"}))
        self.assertEqual((cloud.status_code, cloud.json()), (503, {"detail": "Receipt failed"}))
        self.assertNotIn("synthetic provider details", "\n".join(logs.output))
        self.gateway.send.assert_called_once()
        self.ingest.assert_called_once()


class CloudRoleContracts(unittest.TestCase):
    def test_asgi_apps_expose_only_their_role_routes(self):
        for app, allowed in (
            (api.webhook, "/webhook"),
            (api.publisher, "/publish"),
            (api.worker, "/work"),
        ):
            with self.subTest(role=allowed), TestClient(app) as client:
                for path in {"/webhook", "/publish", "/work", "/openapi.json"} - {allowed}:
                    self.assertEqual(client.post(path, json={}).status_code, 404)

    def test_worker_accepts_uuid_and_distinguishes_invalid_body_shapes(self):
        token = UUID("01234567-89ab-4def-8123-456789abcdef")
        with (
            patch.dict(os.environ, {"DOMAIN": "orders"}, clear=True),
            patch.object(pipeline, "work") as work,
            patch("builtins.print") as diagnostic,
            TestClient(api.worker) as client,
        ):
            response = client.post("/work", json={"token": str(token)})
            self.assertEqual((response.status_code, response.json()), (200, {"ok": True}))
            work.assert_called_once_with("orders", token)
            work.reset_mock()
            for body in ({}, {"token": "bad-token"}):
                failure = client.post("/work", json=body)
                self.assertEqual(
                    (failure.status_code, failure.json()), (503, {"detail": "Task failed"})
                )
            self.assertEqual(client.post("/work", json=[]).status_code, 422)
            work.assert_not_called()
            self.assertEqual(diagnostic.call_count, 2)
            self.assertNotIn("bad-token", str(diagnostic.call_args_list))

    def test_publisher_acknowledges_and_sanitizes_errors(self):
        with (
            patch.object(pipeline, "publish", return_value=0) as publish,
            TestClient(api.publisher) as client,
        ):
            success = client.post("/publish")
            self.assertEqual((success.status_code, success.json()), (200, {"ok": True}))
            publish.assert_called_once_with("orders")
            publish.side_effect = TimeoutError("synthetic queue details")
            failure = client.post("/publish")
            self.assertEqual(
                (failure.status_code, failure.json()), (503, {"detail": "Publication failed"})
            )

    def test_receipt_validates_its_route_without_loading_worker_settings(self):
        body = b'{"entry":[]}'
        signature = hmac.digest(b"fixture", body, "sha256").hex()
        with (
            patch.dict(os.environ, {"META_APP_SECRET": "fixture"}, clear=True),
            TestClient(api.webhook) as client,
        ):
            headers = {"x-hub-signature-256": "sha256=" + signature}
            for line in ("invalid", "1000"):
                os.environ["WHATSAPP_PHONE_NUMBER_ID"] = line
                response = client.post("/webhook", content=body, headers=headers)
                self.assertEqual(response.status_code, 503 if line == "invalid" else 200)


class AdapterContracts(unittest.TestCase):
    def test_local_startup_loads_bom_dotenv_and_keeps_environment_precedence(self):
        home = Path(self.enterContext(tempfile.TemporaryDirectory()))
        (home / ".env").write_text(
            "VERIFY_TOKEN=file-token\nMETA_APP_SECRET=fixture\nWHATSAPP_PHONE_NUMBER_ID=1000\n",
            encoding="utf-8-sig",
        )
        with (
            patch.dict(os.environ, {"VERIFY_TOKEN": "process-token"}, clear=True),
            TestClient(webhook.build(home)) as client,
        ):
            response = client.get(
                "/webhook",
                params={
                    "hub.mode": "subscribe",
                    "hub.verify_token": "process-token",
                    "hub.challenge": "0042",
                },
            )
            self.assertEqual((response.status_code, response.text), (200, "0042"))
            body = b'{"entry":[]}'
            signature = hmac.digest(b"fixture", body, "sha256").hex()
            self.assertEqual(
                client.post(
                    "/webhook",
                    content=body,
                    headers={
                        "x-hub-signature-256": "sha256=" + signature,
                    },
                ).status_code,
                200,
            )
            self.assertTrue((home / "orders.db").is_file())

    def test_voice_provider_precedence_and_french_transcription(self):
        for settings, expected_url, model, key in (
            (
                {"GROQ_API_KEY": "groq", "OPENAI_API_KEY": "openai"},
                "https://api.groq.com",
                "whisper-large-v3-turbo",
                "groq",
            ),
            (
                {"OPENAI_API_KEY": "openai"},
                "https://api.openai.com",
                "gpt-4o-mini-transcribe",
                "openai",
            ),
        ):
            with (
                self.subTest(provider=key),
                patch.dict(os.environ, settings, clear=True),
                patch("piolet.infrastructure.voice.httpx.post") as post,
            ):
                post.return_value.raise_for_status.return_value.json.return_value = {
                    "text": "  Deux plaques standard.  "
                }
                self.assertEqual(Gateway().transcribe(b"synthetic audio"), "Deux plaques standard.")
                args, request = post.call_args
                self.assertTrue(args[0].startswith(expected_url + "/"))
                self.assertEqual(request["data"]["model"], model)
                self.assertEqual(request["data"]["language"], "fr")
                self.assertEqual(request["headers"], {"Authorization": f"Bearer {key}"})
                self.assertEqual(request["timeout"], 40)
                self.assertEqual(request["files"]["file"][1], b"synthetic audio")

    def test_download_does_not_send_credentials_to_unapproved_host(self):
        gateway = Gateway()
        with (
            patch.object(
                gateway, "graph", return_value={"url": "https://media.example.invalid/clip"}
            ),
            patch("piolet.infrastructure.meta.httpx.stream") as stream,
            self.assertLogs("uvicorn.error", level="WARNING"),
            self.assertRaisesRegex(ValueError, "Unexpected media host"),
        ):
            gateway.download("fixture-media")
        stream.assert_not_called()

    def test_local_module_launches_supported_loopback_asgi_target(self):
        with patch("uvicorn.run") as launch:
            runpy.run_module("piolet", run_name="__main__")
        launch.assert_called_once_with(
            "piolet.webhook:app", host="127.0.0.1", port=8788, access_log=False
        )
