def test_metadata_check(client):
    response = client.get("/api/v1/metadata")

    assert response.status_code == 200
    assert response.json() == {
        "project_name": "Enterprise AI Workspace API",
        "api_version": "v1",
        "environment": "development",
    }