import logging
import os

import httpx

from .meta import Gateway as MetaGateway

log = logging.getLogger("uvicorn.error")


def transcribe(audio: bytes) -> str:
    key = os.getenv("GROQ_API_KEY")
    log.info("Transcribing via %s", "Groq" if key else "OpenAI")
    if key:
        url = "https://api.groq.com/openai/v1/audio/transcriptions"
        model = "whisper-large-v3-turbo"
    else:
        key = os.environ["OPENAI_API_KEY"]
        url = "https://api.openai.com/v1/audio/transcriptions"
        model = "gpt-4o-mini-transcribe"
    response = httpx.post(
        url,
        headers={"Authorization": f"Bearer {key}"},
        data={
            "model": model,
            "language": "fr",
            "response_format": "json",
            "prompt": "PIOLET. Plaques standard, hydrofuges, grand format, compactes, les petites, les grandes, mètres carrés.",
        },
        files={"file": ("voice.ogg", audio, "audio/ogg")},
        timeout=40,
    )
    text = response.raise_for_status().json()["text"].strip()
    log.info("Transcription received, nonempty=%s", bool(text))
    return text


class Gateway(MetaGateway):
    """Combine Meta messaging and transcription for legacy gateway factories."""

    transcribe = staticmethod(transcribe)
