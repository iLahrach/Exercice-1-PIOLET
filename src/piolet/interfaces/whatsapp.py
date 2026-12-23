"""WhatsApp webhook HTTP adapters."""

import hmac
import json
import logging
import os
from contextlib import asynccontextmanager

import httpx
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse
from starlette.concurrency import run_in_threadpool

log = logging.getLogger("uvicorn.error")


def verify(request: Request):
    q = request.query_params
    token = os.getenv("VERIFY_TOKEN")
    if (
        not token
        or q.get("hub.mode") != "subscribe"
        or not hmac.compare_digest(q.get("hub.verify_token", ""), token)
    ):
        raise HTTPException(403)
    return PlainTextResponse(q.get("hub.challenge", ""))


async def signed(request: Request, process):
    body = await request.body()
    secret = os.environ["META_APP_SECRET"]
    signature = "sha256=" + hmac.digest(secret.encode(), body, "sha256").hex()
    if not secret or not hmac.compare_digest(
        signature, request.headers.get("x-hub-signature-256", "")
    ):
        log.warning("Webhook signature rejected")
        raise HTTPException(403)
    try:
        await run_in_threadpool(process, json.loads(body))
        log.info("Webhook processing complete")
    except Exception as exc:
        status = (
            exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
        )
        log.error("Webhook failure: %s status=%s", type(exc).__name__, status)
        raise HTTPException(503, "Processing failed") from None
    return {"ok": True}


def create_webhook(
    name, db, setup, configuration, handle, gateway, status_handler=None
):
    """One application per process, with a private config directory and SQLite file."""

    @asynccontextmanager
    async def lifespan(app):
        load_dotenv(db.parent / ".env", encoding="utf-8-sig")
        setup(db)
        yield

    application = FastAPI(
        title=name, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
    )
    application.get("/webhook")(verify)

    def process(payload):
        cfg = configuration()
        for entry in payload.get("entry", []):
            for change in entry["changes"]:
                value = change["value"]
                line = value.get("metadata", {}).get("phone_number_id")
                if not line:
                    continue
                if status_handler and value.get("statuses"):
                    status_handler(db, cfg, line, value["statuses"])
                for msg in value.get("messages", []):
                    handle(db, cfg, line, msg, gateway())

    @application.post("/webhook")
    async def receive(request: Request):
        return await signed(request, process)

    return application
