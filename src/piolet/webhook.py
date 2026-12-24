from functools import partial

from .application.interpretation import interpret
from .config import config, local_data_dir, local_home
from .infrastructure.groq import propose
from .infrastructure.meta import Gateway
from .infrastructure.sqlite import setup
from .infrastructure.voice import transcribe
from .interfaces.whatsapp import create_webhook
from .service import handle, handle_message

HOME = local_home()


def build(home=HOME, gateway=None):
    if gateway is not None:
        return create_webhook("PIOLET", home / "orders.db", setup, config, handle, gateway)
    handler = partial(
        handle_message, transcribe=transcribe, interpreter=partial(interpret, provider=propose)
    )
    return create_webhook(
        "PIOLET", home / "orders.db", setup, config, handler, Gateway
    )


app = build(local_data_dir(HOME))
