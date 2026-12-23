import os
from pathlib import Path

from whatsapp import create_webhook

from .service import handle, setup
from .voice import Gateway

HOME = Path(__file__).resolve().parent


def config():
    return {"shop": os.environ["WHATSAPP_PHONE_NUMBER_ID"]}


def build(home=HOME, gateway=Gateway):
    return create_webhook("PIOLET", home / "orders.db", setup, config, handle, gateway)


app = build(Path(os.getenv("PIOLET_DATA_DIR", HOME)))
