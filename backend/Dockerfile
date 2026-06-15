# Merged service: FastAPI backend + in-process multi-agent brain.
# Build from the REPO ROOT (compose sets context: .):
#   docker build -f backend/Dockerfile -t psychology-backend .
FROM python:3.11-slim

WORKDIR /app

# System deps (build tools for some wheels, curl for healthcheck)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential git curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps for BOTH the backend and the agent brain (one service).
COPY backend/requirements.txt ./backend-requirements.txt
COPY agent/requirements.txt ./agent-requirements.txt
RUN pip install --no-cache-dir -r backend-requirements.txt -r agent-requirements.txt

# Pre-download the embedding model so the first chat isn't slow.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')" || true

# Copy source: the backend app and the agent brain package.
COPY backend /app/backend
COPY agent /app/agent

WORKDIR /app/backend
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=25s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Dev mode with hot reload.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]
