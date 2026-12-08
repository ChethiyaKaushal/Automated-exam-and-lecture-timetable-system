import pytest


@pytest.fixture(autouse=True)
def no_real_gemini(monkeypatch):
    """Tests never call the real Gemini, even when GEMINI_API_KEY is set on the machine."""
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)