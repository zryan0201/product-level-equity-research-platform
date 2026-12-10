# Product-Level Equity Intelligence API — serving image.
#
# Model: read-only serving of a prebuilt SQLite DB. The DB is rebuilt OFFLINE
# (python3 -m etl.build_database) and baked into the image, so every deploy ships
# a known, immutable data snapshot ("rebuild + release"). No runtime writes, no
# DB server to operate. To swap data without rebuilding the image, mount a disk
# and set DB_PATH (see DEPLOY.md).

FROM python:3.11-slim

# Faster, quieter, no .pyc clutter
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PORT=8000

WORKDIR /app

# Install serving deps first (better layer caching)
COPY requirements-serve.txt .
RUN pip install --no-cache-dir -r requirements-serve.txt

# App code + the prebuilt database snapshot
COPY app/ ./app/
COPY product_intel.db ./product_intel.db
COPY data/product_revenue/ ./data/product_revenue/
COPY data/offering_profiles/ ./data/offering_profiles/
COPY data/company_information/ ./data/company_information/
COPY data/quarterly_filings.json ./data/quarterly_filings.json

EXPOSE 8000

# Platforms (Render/Railway/Fly) inject $PORT; default to 8000 locally.
# Shell form so ${PORT} expands.
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT}
