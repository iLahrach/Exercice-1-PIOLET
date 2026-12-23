"""Compatibility imports for the standalone service."""

from .application.turns import handle
from .infrastructure.sqlite import setup

__all__ = ["handle", "setup"]
