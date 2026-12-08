#!/usr/bin/env bash
# ./run.sh [setup|start|check]  -- a wrapper around run.py (see there).
# Works in bash on Linux and macOS. On Windows use PowerShell: py run.py <command>
# (in Git Bash, Ctrl+C may not reach run.py, leaving the servers running).
cd "$(dirname "$0")" || exit 1
for py in python3 python py; do
  # Skip the Windows Store "python3" stub, which exists but cannot run anything.
  if command -v "$py" >/dev/null 2>&1 && "$py" -c 'import sys; sys.exit(sys.version_info < (3, 8))' 2>/dev/null; then
    exec "$py" run.py "$@"
  fi
done
echo "Python 3 not found. Install Python 3.11 from https://www.python.org/downloads/" >&2
exit 1
