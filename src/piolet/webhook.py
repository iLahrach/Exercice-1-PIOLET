import os
from pathlib import Path

from .application.turns import handle
from .config import config, local_home
from .infrastructure.sqlite import setup
from .infrastructure.voice import Gateway
from .interfaces.whatsapp import create_webhook

HOME = local_home()


def build(home=HOME, gateway=Gateway):
    return create_webhook("PIOLET", home / "orders.db", setup, config, handle, gateway)


app = build(Path(os.getenv("PIOLET_DATA_DIR", HOME)))
