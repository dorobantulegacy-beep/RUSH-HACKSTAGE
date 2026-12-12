EXPECTED = {
    "/api/festivals": {"get", "post"},
    "/api/festivals/{festival_id}/brand": {"put"},
    "/api/festivals/{festival_id}/logo": {"post"},
    "/api/festivals/{festival_id}/brand/analyze": {"post"},
    "/api/festivals/{festival_id}/brand/extract-brandbook": {"post"},
    "/api/festivals/{festival_id}/brand/extract-socials": {"post"},
    "/api/festivals/{festival_id}/join": {"post"},
    "/api/festivals/{festival_id}/unlock": {"post"},
    "/api/festivals/{festival_id}/moments": {"get"},
    "/api/moments": {"post"},
    "/api/moments/{moment_id}/assets": {"post"},
    "/api/moments/{moment_id}/assets/{file_id}": {"delete"},
    "/api/moments/{moment_id}/assets/{file_id}/location": {"patch"},
    "/api/moments/{moment_id}/process": {"post"},
    "/api/moments/{moment_id}/status": {"get"},
    "/api/moments/{moment_id}/regenerate-copy": {"post"},
    "/api/moments/{moment_id}/rerender-carousel": {"post"},
    "/api/moments/{moment_id}/livestream-clips": {"post"},
    "/api/moments/{moment_id}/livestream-clips/{rank}/style": {"post"},
    "/api/moments/{moment_id}/youtube-ingest": {"post"},
    "/api/ai/status": {"get"},
    "/api/feed": {"get", "post"},
    "/api/feed/{post_id}/like": {"post"},
    "/api/feed/{post_id}/comments": {"post"},
    "/api/chat/channels": {"get"},
    "/api/chat/channels/{channel_id}/messages": {"get", "post"},
}


def test_openapi_contains_all_19_endpoints(client):
    schema = client.get("/openapi.json").json()
    paths = schema["paths"]

    for path, methods in EXPECTED.items():
        assert path in paths, f"Lipsește ruta {path}"
        for method in methods:
            assert method in paths[path], f"Lipsește {method.upper()} {path}"
            operation = paths[path][method]
            assert operation.get("summary"), f"Lipsește summary pentru {method.upper()} {path}"
            assert operation.get("description"), (
                f"Lipsește description pentru {method.upper()} {path}"
            )

    api_paths = {path for path in paths if path.startswith("/api/")}
    assert api_paths == set(EXPECTED) | {"/api/health"}

    operation_count = sum(len(methods) for methods in EXPECTED.values())
    assert operation_count == 29


def test_openapi_has_examples(client):
    schema = client.get("/openapi.json").json()
    paths = schema["paths"]

    blocked = set()

    for path, methods in EXPECTED.items():
        if path in blocked:
            continue
        for method in methods:
            operation = paths[path][method]
            success = next(
                (code for code in ("200", "201", "202") if code in operation["responses"]),
                None,
            )
            assert success, f"Lipsește răspunsul de succes pentru {method.upper()} {path}"
            content = operation["responses"][success].get("content", {}).get("application/json")
            assert content and content.get("examples"), (
                f"Lipsește exemplul de răspuns pentru {method.upper()} {path}"
            )

    health = paths["/api/health"]["get"]["responses"]["200"]["content"]["application/json"]
    assert health.get("examples")

