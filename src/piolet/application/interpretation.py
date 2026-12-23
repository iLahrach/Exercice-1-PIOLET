"""Resolve rules first, then validate optional provider proposals."""

import logging
from typing import Literal, Protocol

from pydantic import BaseModel, ConfigDict

from piolet.domain.commands import Intent, parse

log = logging.getLogger("uvicorn.error")


class Proposal(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    tool: Literal["quote", "history", "catalog", "help", "unknown"]
    product: Literal["STD", "HYD", "MINI", "wet", "none"]


class IntentProvider(Protocol):
    def __call__(self, text: str, awaiting_format: bool) -> str | None: ...


def validated_proposal(
    provider: IntentProvider, text: str, awaiting_format: bool
) -> Proposal | None:
    raw = provider(text, awaiting_format)
    if raw is None:
        return None
    try:
        proposal = Proposal.model_validate_json(raw)
    except ValueError as exc:
        log.warning("Classification unavailable: %s", type(exc).__name__)
        return None
    log.info("Intent proposal: %s", proposal.tool)
    return proposal


def interpret(
    text: str, awaiting_format: bool = False, *, provider: IntentProvider | None = None
) -> Intent:
    resolved = parse(text)
    if isinstance(resolved, Intent):
        return resolved
    candidate = validated_proposal(provider, text, awaiting_format) if provider else None
    if (
        candidate
        and candidate.tool == "quote"
        and (resolved.quantity or candidate.product != "none")
    ):
        return Intent(
            tool="quote", product=candidate.product, quantity=resolved.quantity, area=resolved.area
        )
    if candidate and candidate.tool in ("history", "catalog", "help"):
        return Intent(tool=candidate.tool)
    return Intent(tool="unknown")
