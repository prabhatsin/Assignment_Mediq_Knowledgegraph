# ICMR Clinical Q&A API + UI. No PDFs are included or served: citations link to the
# official ICMR/NCDC PDF URLs with #page=N. Secrets come from the environment at run time.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 \
    ASK_COUNTER_FILE=/app/data/ask_counter.json
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# application code, the UI and small metadata (no PDFs, no extraction cache)
COPY *.py manifest.jsonl ./
COPY static/ static/
COPY data/pages.jsonl data/page_class.jsonl data/

RUN useradd --create-home app && chown -R app /app
USER app

EXPOSE 8000
HEALTHCHECK CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:%s/health' % os.getenv('PORT', '8000'))"
# Railway (and similar hosts) set PORT; locally it defaults to 8000.
CMD ["sh", "-c", "exec uvicorn api:app --host 0.0.0.0 --port ${PORT:-8000}"]
