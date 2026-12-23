FROM python:3.13-slim
WORKDIR /app
COPY piolet/requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt && useradd -u 10001 demo
COPY whatsapp.py ./
COPY piolet/*.py piolet/
RUN install -d -m 700 -o demo /data
ENV PIOLET_DATA_DIR=/data
USER demo
ENV PYTHONDONTWRITEBYTECODE=1
EXPOSE 8080
CMD ["uvicorn","piolet.webhook:app","--host","0.0.0.0","--port","8080","--no-access-log"]
