"""Only service credentials from Application Default Credentials, never Meta secrets."""

import base64
import json
from functools import lru_cache

import google.auth
from google.auth.transport.requests import AuthorizedSession

from .config import task_settings


@lru_cache
def session():
    credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    return AuthorizedSession(credentials)


def enqueue(domain, token, attempt):
    settings = task_settings(domain)
    root, url = settings.queue, settings.url
    task = {
        "name": f"{root}/tasks/t-{token}-{attempt}",
        "httpRequest": {
            "url": url + "/work",
            "httpMethod": "POST",
            "headers": {"Content-Type": "application/json"},
            "body": base64.b64encode(
                json.dumps({"token": str(token)}).encode()
            ).decode(),
            "oidcToken": {
                "serviceAccountEmail": settings.caller,
                "audience": url,
            },
        },
    }
    result = session().post(
        "https://cloudtasks.googleapis.com/v2/" + root + "/tasks",
        json={"task": task},
        timeout=8,
    )
    if result.status_code != 409:  # replay after publication but before database commit
        result.raise_for_status()
