"""WhatsApp webhook HTTP adapters."""

import hmac
import json
import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse
from starlette.concurrency import run_in_threadpool

from piolet.config import load_local_env, signing_secret, verify_token

from .messages import message_batches

log = logging.getLogger("uvicorn.error")


def verify(request: Request):
    q = request.query_params
    token = verify_token()
    if (
        not token
        or q.get("hub.mode") != "subscribe"
        or not hmac.compare_digest(q.get("hub.verify_token", ""), token)
    ):
        raise HTTPException(403)
    return PlainTextResponse(q.get("hub.challenge", ""))


async def signed(request: Request, process, *, failure_detail: str = "Processing failed"):
    body = await request.body()
    secret = signing_secret()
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
        raise HTTPException(503, failure_detail) from None
    return {"ok": True}


def create_webhook(
    name, db, setup, configuration, handle, gateway, status_handler=None
):
    """One application per process, with a private config directory and SQLite file."""

    @asynccontextmanager
    async def lifespan(app):
        load_local_env(db.parent)
        setup(db)
        yield

    application = FastAPI(
        title=name, lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None
    )
    application.get("/webhook")(verify)

    def process(payload):
        cfg = configuration()
        for batch in message_batches(payload):
            if not batch.line:
                continue
            if status_handler and batch.value.get("statuses"):
                status_handler(db, cfg, batch.line, batch.value["statuses"])
            for msg in batch.messages:
                handle(db, cfg, batch.line, msg, gateway())

    @application.post("/webhook")
    async def receive(request: Request):
        return await signed(request, process)

    return application
