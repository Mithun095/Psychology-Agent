"""Groq keys can be a comma list, a single key, or numbered GROQ_API_KEY_N lines (one per line)."""
from core import config


def _keys(monkeypatch, env, comma="", single=""):
    for k in list(__import__("os").environ):
        if k.startswith("GROQ_API_KEY_"):
            monkeypatch.delenv(k, raising=False)
    for k, v in env.items():
        monkeypatch.setenv(k, v)
    monkeypatch.setattr(config, "_ROOT_ENV", "/nonexistent/.env")  # only the env vars above
    s = config.settings.model_copy(update={"groq_api_keys": comma, "groq_api_key": single})
    return s.groq_keys


def test_numbered_keys_in_order(monkeypatch):
    env = {"GROQ_API_KEY_2": "k2", "GROQ_API_KEY_10": "k10", "GROQ_API_KEY_1": "k1"}
    assert _keys(monkeypatch, env) == ["k1", "k2", "k10"]  # numeric, not text, order


def test_mixed_and_deduplicated(monkeypatch):
    env = {"GROQ_API_KEY_1": "a", "GROQ_API_KEY_2": '"c"'}
    assert _keys(monkeypatch, env, comma="a, b") == ["a", "b", "c"]


def test_comma_list_still_works(monkeypatch):
    assert _keys(monkeypatch, {}, comma="x,y , ,z") == ["x", "y", "z"]
    assert _keys(monkeypatch, {}, single="solo") == ["solo"]
