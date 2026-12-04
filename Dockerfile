FROM python:3.12.8-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONPATH=/app/src VOICEAUDIT_LOG_LEVEL=WARNING
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY src ./src
COPY tests ./tests
COPY pytest.ini Makefile ./
# Default: end-to-end demo on generated evaluation data (~5 s on one core)
CMD ["python", "-m", "voiceaudit.cli", "demo", "--n", "20000"]
