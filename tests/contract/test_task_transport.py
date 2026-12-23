import base64
import json
import os
import unittest
from unittest.mock import patch
from uuid import uuid4

from fastapi.testclient import TestClient

from cloud import api, pipeline, transport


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
