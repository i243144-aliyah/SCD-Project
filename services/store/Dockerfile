FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016 AS build
WORKDIR /app
COPY services/store/requirements.txt .
COPY libs/ideacommon/ ./libs/ideacommon/
COPY config/pricing.yaml ./config/pricing.yaml
ARG PIP_INDEX_URL
ARG PIP_TRUSTED_HOST
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt ./libs/ideacommon

FROM python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016
RUN useradd -m app
WORKDIR /app
COPY --from=build /install /usr/local
COPY services/store/src/ ./services/store/src/
COPY services/store/alembic.ini ./services/store/alembic.ini
COPY services/store/alembic/ ./services/store/alembic/
WORKDIR /app/services/store
ENV PYTHONPATH=/app
ARG GIT_SHA=unknown
ENV GIT_SHA=$GIT_SHA
USER app
EXPOSE 8000
CMD ["uvicorn", "services.store.src.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
