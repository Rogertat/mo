"""Shared Reactor mock helpers for Adobe Tags integration tests."""


def mock_reactor_library_get_response(
    request,
    *,
    state: str = "development",
    name: str = "Web SDK Library",
):
    """Return a GET /libraries/{id} mock response, or None if the request doesn't match."""
    import httpx

    if request.method != "GET":
        return None
    url = str(request.url)
    if "/relationships/" in url or "/builds" in url:
        return None
    marker = "/libraries/"
    if marker not in url:
        return None
    library_id = url.split(marker, 1)[1].split("/")[0].split("?")[0]
    if not library_id:
        return None
    return httpx.Response(
        200,
        json={"data": {"id": library_id, "attributes": {"state": state, "name": name}}},
    )
