"""Test setup: make `app` (server/) and the brain packages (server/brain/) importable,
and point the app at a throwaway database on the local Mongo (127.0.0.1:27017)."""
import os
import sys

os.environ.setdefault("DATABASE_URL", "mongodb://localhost:27017/psych_test")
os.environ.setdefault("DATABASE_NAME", "psych_test")

_SERVER = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
for p in (_SERVER, os.path.join(_SERVER, "brain")):
    if p not in sys.path:
        sys.path.insert(0, p)

import pytest  # noqa: E402


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def db(anyio_backend):
    """A clean database per test (dropped afterwards), with the app's indexes."""
    from app.utils import database
    # Each test drops this database: never let it be the real one.
    assert os.environ["DATABASE_NAME"] != "psychology", "tests must not run against the real database"
    await database.connect_to_mongo()
    await database.db_client.drop_database(os.environ["DATABASE_NAME"])
    await database.create_indexes()
    yield database.get_database()
    await database.db_client.drop_database(os.environ["DATABASE_NAME"])
    await database.close_mongo_connection()


@pytest.fixture(autouse=True)
def _no_conversation_reviewer(monkeypatch):
    """Change 3's reviewer is a live 120b call: off unless a test turns it on (test_conversation_reviewer)."""
    from core.config import settings
    monkeypatch.setattr(settings, "enable_conversation_review", False)
    monkeypatch.setattr(settings, "enable_evidence_agent", False)
