# syntax=docker/dockerfile:1
FROM python:3.13-slim
WORKDIR /app
RUN --mount=type=bind,target=/build,rw pip install --no-cache-dir "/build[cloud]" && useradd -u 10001 demo
USER demo
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["uvicorn", "cloud.api:webhook", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]
