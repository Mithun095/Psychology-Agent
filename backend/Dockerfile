# Single service: FastAPI API + in-process multi-agent brain (backend/brain).
# Build from the repo root (compose sets context: .):
#   docker build -f backend/Dockerfile -t psychology-backend .
FROM python:3.11-slim

WORKDIR /app

# System deps (build tools for some wheels, curl for healthcheck)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential git curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps (one merged file: API + brain).
COPY backend/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Pre-download the embedding model so the first chat isn't slow.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')" || true

# Copy the service (app/ + brain/).
COPY backend /app/backend

WORKDIR /app/backend
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=25s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Dev mode with hot reload.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
