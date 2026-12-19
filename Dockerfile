# Adapter-only image. The trusted Buzz harness and buzz CLI are not included.
FROM python:3.12-slim
RUN useradd --system --uid 10001 --create-home connector
WORKDIR /app
COPY --chown=connector:connector buzz-acp.py routing_metadata.py replay_guard.py ./
USER 10001:10001
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python3", "/app/buzz-acp.py"]
