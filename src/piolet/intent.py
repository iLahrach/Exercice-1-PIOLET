"""Compatibility entry points wired to the Groq proposal adapter."""

from .application.interpretation import Proposal, validated_proposal
from .application.interpretation import interpret as resolve_intent
from .domain.commands import Intent
from .infrastructure.groq import propose as groq_proposal

__all__ = ["Intent", "Proposal", "interpret", "propose"]


def propose(text: str, awaiting_format: bool = False) -> Proposal | None:
    return validated_proposal(groq_proposal, text, awaiting_format)


def interpret(text: str, awaiting_format: bool = False) -> Intent:
    return resolve_intent(text, awaiting_format, provider=groq_proposal)
