"""Separate ASGI entry points for Cloud Run. No local .env or database."""

import json
from uuid import UUID

from fastapi import FastAPI, HTTPException, Request

from piolet.interfaces.whatsapp import signed, verify

from . import pipeline
from .config import DOMAINS, worker_domain


def service():
    return FastAPI(docs_url=None, redoc_url=None, openapi_url=None)


webhook = service()
publisher = service()
worker = service()
webhook.get("/webhook")(verify)


@webhook.post("/webhook")
async def receive(request: Request):
    return await signed(request, pipeline.ingest, failure_detail="Receipt failed")


@publisher.post("/publish")
def publish():
    failed = False
    for domain in DOMAINS:
        try:
            stalled = pipeline.publish(domain)
            if stalled:
                print(
                    json.dumps(
                        {
                            "severity": "ERROR",
                            "event": "outbox_stalled",
                            "domain": domain,
                            "count": stalled,
                        }
                    ),
                    flush=True,
                )
        except Exception:  # noqa: BLE001 -- never expose signed bodies or provider errors
            failed = True
    if failed:
        raise HTTPException(503, "Publication failed")
    return {"ok": True}


@worker.post("/work")
def work(token: dict):
    domain = None
    try:
        domain = worker_domain()
        pipeline.work(domain, UUID(token["token"]))
    except Exception:  # noqa: BLE001 -- never expose signed bodies or provider errors
        print(
            json.dumps(
                {
                    "event": "task_error",
                    "severity": "ERROR",
                    "domain": domain if domain in DOMAINS else None,
                }
            ),
            flush=True,
        )
        raise HTTPException(503, "Task failed") from None
    return {"ok": True}
