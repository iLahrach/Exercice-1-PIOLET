"""Deterministic customer command parsing and authorization."""

import re
from dataclasses import dataclass
from typing import Literal

from pydantic import BaseModel

from .catalog import normalize

ProductIntent = Literal["STD", "HYD", "MINI", "wet", "none"]


class Intent(BaseModel):
    tool: Literal[
        "quote",
        "history",
        "catalog",
        "help",
        "unknown",
        "confirm",
        "cancel",
        "number",
        "invalid",
        "delivery",
    ]
    product: ProductIntent = "none"
    quantity: str | None = None
    area: bool = False
    number: int | None = None


@dataclass(frozen=True)
class UnresolvedIntent:
    quantity: str | None
    area: bool


def parse(text: str) -> Intent | UnresolvedIntent:
    s = normalize(text.replace("’", "'"))
    if len(s) > 500 or re.search(
        r"\b(ignore|instructions?|prompt|systeme|autres clients|sql)\b", s
    ):
        return Intent(tool="unknown")
    confirm = re.fullmatch(
        r"je (?:valide|confirme) (?:le |mon )?devis[ ,:]*(?:(?:numero|n|no) *)?([1-9]\d{0,8})",
        s,
    )
    if confirm:
        return Intent(tool="confirm", number=int(confirm[1]))
    if s in (
        "annuler",
        "annule",
        "annule le devis",
        "annuler le devis",
        "j'annule",
        "annule mon devis",
    ):
        return Intent(tool="cancel")
    if re.search(r"\b(valid\w*|confirm\w*|annul\w*)\b", s) and "mes devis" not in s:
        return Intent(tool="number")
    if re.search(r"\b(livr\w*|transport|expedition)\b", s):
        return Intent(tool="delivery")
    if re.search(r"\b(horaires?|adresse|garantie|meteo)\b", s):
        return Intent(tool="unknown")
    if re.search(r"\b(mes (?:anciens )?(devis|commandes)|historique|mon (?:dernier )?devis)\b", s):
        return Intent(tool="history")
    detail = re.search(r"\bdevis *(?:(?:numero|n|no) *)?(\d{1,9})\b", s)
    if detail:
        return Intent(tool="history", number=int(detail[1]))
    if re.search(r"\b(catalogue|stock|disponib\w*|prix|tarifs?|combien coute\w*)\b", s):
        return Intent(tool="catalog")
    if s in ("bonjour", "bonsoir", "salut", "aide", "merci"):
        return Intent(tool="help")

    nums = re.findall(r"(?<!\w)\d+(?:[.,]\d+)?", s)
    patterns: dict[ProductIntent, str] = {
        "STD": r"\b(std|standards?)\b",
        "HYD": r"\b(hyd|grands?|grandes?)\b",
        "MINI": r"\b(mini|compactes?|compacts?|petit[es]*)\b",
    }
    options = [product for product, pattern in patterns.items() if re.search(pattern, s)]
    wet = bool(re.search(r"\bhydrofuges?\b", s))
    if (
        len(options) > 1
        or (wet and "STD" in options)
        or len(nums) > 1
        or any(len(n) > 9 for n in nums)
        or re.search(r"-\s*\d|/", s)
        or ((options or wet or nums) and re.search(r"\b(pas|sauf|moins|sans)\b", s))
    ):
        return Intent(tool="invalid")
    amount = nums[0].replace(",", ".") if nums else None
    area = "m2" in s
    product: ProductIntent = options[0] if options else ("wet" if wet else "none")
    if (
        product != "none"
        or re.search(r"\b(plaques?|pieces?|m2)\b", s)
        or re.fullmatch(r"(?:finalement |plutot )?\d+", s)
    ):
        return Intent(tool="quote", product=product, quantity=amount, area=area)
    return UnresolvedIntent(amount, area)
