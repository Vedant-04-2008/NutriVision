FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    HF_HOME=/app/.cache/hf \
    PORT=8000

WORKDIR /app

# Install CPU-only PyTorch first so pip does not pull multi-GB CUDA wheels on Linux.
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.16.0+cpu

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt gunicorn==27.0.1

COPY app ./app
COPY data ./data
COPY run.py .

RUN adduser --disabled-password --gecos "" appuser \
    && mkdir -p /app/.cache/hf /app/instance/tmp \
    && chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '8000') + '/health', timeout=3)" || exit 1

# Keep 1 worker so only one heavy AI model is loaded in memory at a time.
CMD ["sh", "-c", "gunicorn --bind 0.0.0.0:${PORT} --workers 1 --threads 4 --timeout 120 run:app"]
