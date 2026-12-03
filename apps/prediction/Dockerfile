
FROM python:3.12-slim-bookworm

# Python configuration

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# System dependencies

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Python dependencies

COPY requirements.txt model-requirements.txt ./

RUN pip install --no-cache-dir \
    -r model-requirements.txt \
    -r requirements.txt \
    && pip check

# Non-root application user

RUN groupadd --gid 10001 appuser \
    && useradd \
       --uid 10001 \
       --gid 10001 \
       --create-home \
       appuser

# Application source code

COPY --chown=10001:10001 \
    __init__.py \
    main.py \
    metrics.py \
    forecaster.py \
    /app/apps/prediction/

# Security

USER 10001:10001

# Application ports

EXPOSE 8001 8002

# Default runtime configuration

ENV MLFLOW_TRACKING_URI=http://192.168.56.10:5000 \
    MODEL_NAME=kubescale-alibaba-cpu-forecaster \
    MODEL_ALIAS=champion \
    PREDICTION_UNIT=normalized_cpu

# Default application

CMD ["uvicorn", "apps.prediction.main:app", \
     "--host", "0.0.0.0", \
     "--port", "8001", \
     "--workers", "1"]
