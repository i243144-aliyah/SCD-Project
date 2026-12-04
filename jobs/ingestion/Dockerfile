# Build the pinned KB image first, then pass its SHA-tagged name through KB_IMAGE.
ARG KB_IMAGE
FROM ${KB_IMAGE}
CMD ["python", "-m", "jobs.ingestion.ingestion", "ingest"]
