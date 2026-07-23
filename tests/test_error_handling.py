def test_error_handling(client):
    response = client.get("/api/v1/debug/error")

    assert response.status_code == 418
    assert response.json() == {
        "error": {
            "code": "example_error",
            "message": "This is a test error.",
        }
    }