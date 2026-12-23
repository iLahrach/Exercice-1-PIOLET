"""Loopback-only local development server."""

import uvicorn

if __name__ == "__main__":
    uvicorn.run("piolet.webhook:app", host="127.0.0.1", port=8788, access_log=False)
