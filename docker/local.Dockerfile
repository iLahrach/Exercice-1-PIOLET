# syntax=docker/dockerfile:1
FROM python:3.13-slim
WORKDIR /app
RUN --mount=type=bind,target=/build,rw pip install --no-cache-dir "/build" && useradd -u 10001 demo
RUN install -d -m 700 -o demo /data
ENV PIOLET_DATA_DIR=/data
USER demo
ENV PYTHONDONTWRITEBYTECODE=1
EXPOSE 8080
CMD ["uvicorn","piolet.webhook:app","--host","0.0.0.0","--port","8080","--no-access-log"]
