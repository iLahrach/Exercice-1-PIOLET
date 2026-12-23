"""Deterministic quotation, draft, and confirmation rules."""

from dataclasses import dataclass
from decimal import Decimal
from math import ceil
from typing import Literal

from .catalog import PRODUCTS

QuoteState = Literal["open", "replaced", "void", "sold", "expired"]
DRAFT_LIFETIME_SECONDS = 1800


@dataclass(frozen=True)
class Quote:
    version: int
    sku: str
    count: int
    state: QuoteState = "open"

    @property
    def is_open(self) -> bool:
        return self.state == "open"

    def can_confirm(self, number: int | None) -> bool:
        return self.is_open and self.version == number


@dataclass(frozen=True)
class Draft:
    product: str
    quantity: str | None
    area: bool

    @property
    def awaits_format(self) -> bool:
        return self.product == "wet"

    @property
    def is_complete(self) -> bool:
        return self.product not in ("none", "wet") and self.quantity is not None

    def expires_at(self, now: float) -> int:
        return int(now) + DRAFT_LIFETIME_SECONDS


def revise_draft(
    quote: Quote | None, previous: Draft | None, change: Draft
) -> Draft | None:
    active = quote if quote and quote.is_open else None
    context = previous or Draft(active.sku if active else "none", None, False)
    product = context.product if change.product == "none" else change.product
    quantity, area = context.quantity, context.area
    if change.quantity is not None:
        quantity, area = change.quantity, change.area
    if quantity is None and previous is None and active and product == active.sku:
        quantity = str(active.count)
    if quantity is not None:
        amount = Decimal(quantity)
        if amount <= 0 or (not area and amount % 1):
            return None
    return Draft(product, quantity, area)


@dataclass(frozen=True)
class Quotation:
    quote: Quote
    unit_cents: int
    covered_area: Decimal

    @property
    def total_cents(self) -> int:
        return self.quote.count * self.unit_cents


def calculate_quote(request: Draft, current: Quote | None) -> Quotation:
    """Price a complete, validated request at the next conversation version."""
    quantity = request.quantity
    if quantity is None:
        raise ValueError("A quotation requires a quantity")
    _, size, unit_cents, _ = PRODUCTS[request.product]
    count = ceil(Decimal(quantity) / Decimal(size)) if request.area else int(quantity)
    previous_version = current.version if current else 0
    quote = Quote(previous_version + 1, request.product, count)
    return Quotation(quote, unit_cents, Decimal(size) * count)


def replacement_version(current: Quote | None, previous: Draft | None) -> int | None:
    if current and (current.is_open or (previous and current.state == "replaced")):
        return current.version
    return None
