FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS build
WORKDIR /app
COPY services/kb/requirements.txt ./requirements.txt
COPY jobs/ingestion/requirements.txt ./ingestion-requirements.txt
COPY jobs/ingestion/download_model.py ./
COPY libs/ideacommon/ ./libs/ideacommon/
COPY config/pricing.yaml ./config/pricing.yaml
ARG PIP_INDEX_URL
ARG PIP_TRUSTED_HOST
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt -r ingestion-requirements.txt ./libs/ideacommon
RUN python download_model.py

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN useradd -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY --from=build /opt/models /opt/models
COPY services/kb/src/ ./src/
COPY services/kb/alembic.ini ./services/kb/alembic.ini
COPY services/kb/alembic/ ./services/kb/alembic/
COPY jobs/ingestion/ingestion/ ./jobs/ingestion/ingestion/
ENV HF_HUB_OFFLINE=1 TRANSFORMERS_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1
ENV OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
ARG GIT_SHA=unknown
ENV GIT_SHA=$GIT_SHA
USER app
EXPOSE 8000
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000"]
