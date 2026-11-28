FROM python:3.11-slim-bookworm

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN pip install --no-cache-dir \
    mlflow==3.18.0 \
    psycopg2-binary \
    boto3

RUN useradd --create-home --uid 10001 mlflow

USER mlflow

EXPOSE 5000

ENTRYPOINT ["mlflow"]
