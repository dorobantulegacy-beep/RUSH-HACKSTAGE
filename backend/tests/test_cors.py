def test_cors_allows_localhost_and_lan(client):
    for origin in ("http://localhost:3000", "http://192.168.1.50:3000"):
        response = client.options(
            "/api/festivals",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "POST",
                "Access-Control-Request-Headers": "content-type",
            },
        )
        assert response.status_code == 200
        assert response.headers["access-control-allow-origin"] == origin


def test_cors_rejects_unknown_origin(client):
    response = client.options(
        "/api/festivals",
        headers={
            "Origin": "http://evil.example:3000",
            "Access-Control-Request-Method": "POST",
        },
    )
    assert "access-control-allow-origin" not in response.headers
