"""Resolve standalone configuration and storage at composition."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv


def local_home() -> Path:
    source_tree = Path(__file__).resolve().parents[2]
    if (source_tree / "src" / "piolet" / "config.py").is_file():
        return source_tree / "piolet"
    working_directory = Path.cwd()
    local_directory = working_directory / "piolet"
    return local_directory if local_directory.is_dir() else working_directory


def config() -> dict[str, str]:
    return {"shop": whatsapp_line()}


def whatsapp_line() -> str:
    return os.environ["WHATSAPP_PHONE_NUMBER_ID"]


def local_data_dir(home: Path) -> Path:
    return Path(os.getenv("PIOLET_DATA_DIR", home))


def load_local_env(home: Path) -> None:
    load_dotenv(home / ".env", encoding="utf-8-sig")


def verify_token() -> str | None:
    return os.getenv("VERIFY_TOKEN")


def signing_secret() -> str:
    return os.environ["META_APP_SECRET"]


@dataclass(frozen=True)
class GraphSettings:
    version: str
    token: str = field(repr=False)


def graph_settings() -> GraphSettings:
    return GraphSettings(os.environ["GRAPH_VERSION"], whatsapp_token())


def whatsapp_token() -> str:
    return os.environ["WHATSAPP_TOKEN"]


def groq_key() -> str | None:
    return os.getenv("GROQ_API_KEY")


def openai_key() -> str:
    return os.environ["OPENAI_API_KEY"]
