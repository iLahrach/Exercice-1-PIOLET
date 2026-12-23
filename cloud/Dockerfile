FROM python:3.13-slim
WORKDIR /app
COPY piolet/requirements.txt ./
COPY cloud/requirements.txt cloud/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt -r cloud/requirements.txt && useradd -u 10001 demo
COPY whatsapp.py ./
COPY piolet/*.py piolet/
COPY cloud/*.py cloud/*.sql cloud/
USER demo
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["uvicorn", "cloud.api:webhook", "--host", "0.0.0.0", "--port", "8080", "--no-access-log"]
