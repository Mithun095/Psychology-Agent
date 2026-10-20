# Single service: FastAPI API + in-process multi-agent brain (server/brain).
# Build from the repo root (compose sets context: .):
#   docker build -f server/Dockerfile -t psychology-server .
FROM python:3.11-slim

WORKDIR /app

# System deps (build tools for some wheels, curl for healthcheck)
RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential git curl \
    && rm -rf /var/lib/apt/lists/*

# Install Python deps (one merged file: API + brain).
# torch first, CPU-only wheel — sentence-transformers otherwise pulls the CUDA
# build (several GB of nvidia-*/triton packages this container never uses and
# that can blow the Docker VM's disk).
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu
COPY server/requirements.txt ./requirements.txt
RUN pip install --no-cache-dir -r requirements.txt

# Pre-download the embedding model so the first chat isn't slow.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('all-MiniLM-L6-v2')" || true

# Copy the service (app/ + brain/).
COPY server /app/server

WORKDIR /app/server
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=10s --start-period=25s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Hot reload only in development.
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port 8000 $( [ \"$ENVIRONMENT\" = production ] || echo --reload )"]
