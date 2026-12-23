"""Outbound WhatsApp Graph API adapter."""

import logging
import os

import httpx

log = logging.getLogger("uvicorn.error")


class Gateway:
    def graph(self, method, route, **kwargs):
        url = f"https://graph.facebook.com/{os.environ['GRAPH_VERSION']}/{route}"
        headers = {"Authorization": "Bearer " + os.environ["WHATSAPP_TOKEN"]}
        return (
            httpx.request(method, url, headers=headers, timeout=20, **kwargs)
            .raise_for_status()
            .json()
        )

    def download(self, media_id):
        meta = self.graph("GET", media_id)
        url = httpx.URL(meta["url"])
        if (
            url.scheme != "https"
            or url.port is not None
            or not (
                url.host.endswith(".facebook.com")
                or (
                    url.host == "lookaside.fbsbx.com"
                    and url.path.startswith("/whatsapp_business/attachments")
                )
            )
        ):
            log.warning("Media URL rejected")
            raise ValueError("Unexpected media host")
        log.info("Downloading WhatsApp media")
        headers = {"Authorization": "Bearer " + os.environ["WHATSAPP_TOKEN"]}
        with httpx.stream("GET", url, headers=headers, timeout=20) as stream:
            stream.raise_for_status()
            data = bytearray()
            for chunk in stream.iter_bytes():
                data.extend(chunk)
                if len(data) > 10_000_000:
                    raise ValueError("Media too large")
            return bytes(data)

    def send(self, line, sender, reply, pdf):
        payload = {"messaging_product": "whatsapp", "to": sender}
        if pdf:
            self.delivery_stage = "upload"
            media = self.graph(
                "POST",
                line + "/media",
                data={"messaging_product": "whatsapp"},
                files={"file": ("ordonnance.pdf", pdf, "application/pdf")},
            )
            payload.update(
                type="document",
                document={"id": media["id"], "filename": "ordonnance.pdf"},
            )
        else:
            payload.update(type="text", text={"body": reply})
        self.delivery_stage = "send"
        result = self.graph("POST", line + "/messages", json=payload)
        return result["messages"][0]["id"]
