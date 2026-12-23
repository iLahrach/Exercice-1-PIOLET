"""Resolve standalone configuration and storage at composition."""

import os
from pathlib import Path


def local_home() -> Path:
    source_tree = Path(__file__).resolve().parents[2]
    if (source_tree / "src" / "piolet" / "config.py").is_file():
        return source_tree / "piolet"
    working_directory = Path.cwd()
    local_directory = working_directory / "piolet"
    return local_directory if local_directory.is_dir() else working_directory


def config() -> dict[str, str]:
    return {"shop": os.environ["WHATSAPP_PHONE_NUMBER_ID"]}
