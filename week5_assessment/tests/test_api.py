from tests.conftest import TEST_KEY
H = {"x-api-key": TEST_KEY}

def create_session(client):
    response = client.post("/sessions", headers=H, json={"title":"Test chat"})
    assert response.status_code == 200
    return response.json()["id"]

def test_health_is_public(client):
    assert client.get("/health").status_code == 200

def test_missing_key_returns_401(client):
    assert client.post("/sessions", json={}).status_code == 401

def test_invalid_key_returns_403(client):
    assert client.get("/usage", headers={"x-api-key":"wrong"}).status_code == 403

def test_create_session(client):
    data = client.post("/sessions", headers=H, json={"title":"Support"}).json()
    assert data["title"] == "Support" and data["id"]

def test_empty_message_validation(client):
    sid = create_session(client)
    response = client.post(f"/sessions/{sid}/chat", headers=H, json={"message":""})
    assert response.status_code == 422

def test_message_over_2000_validation(client):
    sid = create_session(client)
    response = client.post(f"/sessions/{sid}/chat", headers=H, json={"message":"x"*2001})
    assert response.status_code == 422

def test_chat_success_and_persistence(client):
    sid = create_session(client)
    response = client.post(f"/sessions/{sid}/chat", headers=H, json={"message":"Hello"})
    assert response.status_code == 200
    assert response.json()["answer"] == "This is a mocked answer."
    messages = client.get(f"/sessions/{sid}/messages", headers=H).json()["messages"]
    assert [m["role"] for m in messages] == ["user","assistant"]

def test_session_isolation(client):
    sid = create_session(client)
    response = client.get(f"/sessions/{sid}/messages", headers={"x-api-key":"other-key"})
    assert response.status_code == 403

def test_unknown_session_returns_404(client):
    response = client.get("/sessions/not-a-real-id/messages", headers=H)
    assert response.status_code == 404
    body = response.json()
    assert body["error"] == "not_found" and body["request_id"]

def test_delete_session(client):
    sid = create_session(client)
    assert client.delete(f"/sessions/{sid}", headers=H).status_code == 200
    assert client.get(f"/sessions/{sid}/messages", headers=H).status_code == 404

def test_streaming_mock(client):
    response = client.post("/chat/stream", headers=H, json={"message":"Stream this"})
    assert response.status_code == 200
    assert "mock " in response.text and "mock" in response.text
    assert "event-stream" in response.headers["content-type"]

def test_usage_endpoint(client):
    assert client.get("/usage", headers=H).status_code == 200
