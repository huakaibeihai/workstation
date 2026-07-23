def test_echo_returns_message_and_length(client):
    response = client.post("/api/v1/echo", json={"message": "hello"})

    assert response.status_code == 200
    assert response.json() == {
        "message": "hello",
        "length": 5,
    }


def test_echo_rejects_empty_message(client):
    response = client.post("/api/v1/echo", json={"message": ""})

    assert response.status_code == 422


def test_echo_rejects_message_longer_than_500_characters(client):
    response = client.post("/api/v1/echo", json={"message": "a" * 501})

    assert response.status_code == 422