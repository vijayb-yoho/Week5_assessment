import pytest
from fastapi.testclient import TestClient
from app.main import app, get_store, get_llm_client
from app.store import ChatStore

TEST_KEY = "test-client-key"

class FakeLLM:
    async def ask_gemini(self, messages):
        return ("This is a mocked answer.", "fake-gemini", 12, 7)
    async def stream_gemini(self, messages):
        yield "mock "
        yield "stream"

@pytest.fixture
def client(monkeypatch):
    test_store = ChatStore(":memory:")
    app.dependency_overrides[get_store] = lambda: test_store
    app.dependency_overrides[get_llm_client] = lambda: FakeLLM()
    from app.config import get_settings
    settings = get_settings()
    monkeypatch.setattr(settings, "api_keys", TEST_KEY)
    monkeypatch.setattr(settings, "max_requests_per_day", 1000)
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    test_store.conn.close()
