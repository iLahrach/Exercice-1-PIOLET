"""Run inside a disposable container with --network none."""

import hmac
import importlib.util
import json
import os
import sys
from importlib.resources import files
from pathlib import Path
from unittest.mock import patch

assert os.getuid() != 0
assert not list(Path("/app").rglob(".env"))
assert not list(Path("/app").rglob("*.db"))
assert importlib.util.find_spec("cabinet_app") is None
assert importlib.util.find_spec("pypdf") is None
assert importlib.util.find_spec("tests") is None
os.environ.update(
    META_APP_SECRET="fixture",
    VERIFY_TOKEN="challenge",
    WHATSAPP_PHONE_NUMBER_ID="10001",
)
from fastapi.testclient import TestClient

cloud = sys.argv[1] == "cloud"
if cloud:
    assert all(
        files("cloud").joinpath(name).is_file()
        for name in ("common.sql", "orders.sql", "grants.sql")
    )
    from cloud.api import publisher, worker
    from cloud.api import webhook as app

    assert TestClient(worker).get("/webhook").status_code == 404
    assert TestClient(publisher).get("/webhook").status_code == 404
else:
    assert importlib.util.find_spec("psycopg") is None
    from piolet.webhook import app

with TestClient(app) as client:
    assert client.get("/api/live").status_code == 404
    assert client.get("/webhook").status_code == 403
    assert (
        client.get(
            "/webhook",
            params={
                "hub.mode": "subscribe",
                "hub.challenge": "42",
                "hub.verify_token": "challenge",
            },
        ).text
        == "42"
    )
    payload = {
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "metadata": {"phone_number_id": "999"},
                            "messages": [
                                {"type": "text", "from": "1", "id": "example"}
                            ],
                        }
                    }
                ]
            }
        ]
    }
    raw = json.dumps(payload).encode()
    assert client.post("/webhook", content=raw).status_code == 403
    signature = "sha256=" + hmac.digest(b"fixture", raw, "sha256").hex()
    with patch(
        "cloud.pipeline.connect" if cloud else "piolet.webhook.Gateway.send",
        side_effect=AssertionError,
    ) as action:
        assert (
            client.post(
                "/webhook", content=raw, headers={"x-hub-signature-256": signature}
            ).status_code
            == 200
        )
        action.assert_not_called()

print("Smoke OK", sys.argv[1])
