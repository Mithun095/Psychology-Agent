#!/usr/bin/env bash
# Push the Gradio demo to a Hugging Face Space.
# Usage: space/deploy.sh <hf-username>/<space-name>   (after `hf auth login`)
set -euo pipefail
REPO="${1:?usage: space/deploy.sh <hf-username>/<space-name>}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
cp "$ROOT"/space/{app.py,requirements.txt,README.md} "$STAGE"/
rsync -a --exclude venv --exclude __pycache__ --exclude eval \
  --exclude data/raw --exclude data/scripts --exclude rag/chroma_db \
  "$ROOT/server/brain/" "$STAGE/brain/"
hf upload "$REPO" "$STAGE" . --repo-type space --commit-message "Deploy Aria demo"
