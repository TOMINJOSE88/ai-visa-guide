# AI Visa Guide: the API and the web page in one small image.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

# Install packages first, so Docker can reuse this layer when only the code changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Only what the running app needs. The data pipeline, tests and raw data stay out.
COPY api ./api
COPY visa_engine ./visa_engine
COPY llm ./llm
COPY gold ./gold
COPY web ./web

# Do not run as root.
RUN useradd --create-home appuser
USER appuser

# Hosts such as Cloud Run and Render set PORT. Locally it defaults to 8000.
ENV PORT=8000
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s \
  CMD python -c "import os,urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/health')"

# sh fills in ${PORT}, and exec hands over to uvicorn so it receives stop signals.
CMD ["sh", "-c", "exec uvicorn api.main:app --host 0.0.0.0 --port ${PORT}"]
