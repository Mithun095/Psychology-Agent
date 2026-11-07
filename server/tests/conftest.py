"""Test setup: make `app` (server/) and the brain packages (server/brain/) importable."""
import os
import sys

_SERVER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (_SERVER, os.path.join(_SERVER, "brain")):
    if p not in sys.path:
        sys.path.insert(0, p)
