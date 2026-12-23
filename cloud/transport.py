"""Only service credentials from Application Default Credentials, never Meta secrets."""

import base64
import json
import os
from functools import lru_cache

import google.auth
from google.auth.transport.requests import AuthorizedSession


@lru_cache
def session():
    credentials, _ = google.auth.default(
        scopes=["https://www.googleapis.com/auth/cloud-platform"]
    )
    return AuthorizedSession(credentials)


def enqueue(domain, token, attempt):
    root = os.environ["QUEUE_ROOT"] + "/queues/piolet-" + domain
    url = os.environ[domain.upper() + "_URL"]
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
                "serviceAccountEmail": os.environ[domain.upper() + "_CALLER"],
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
