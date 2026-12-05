"""An in-memory Forgejo for the tests: the few API calls Lecta makes, through an httpx.MockTransport."""

from __future__ import annotations

import json

import httpx

TOKEN = "forgejo-test-token"


class FakeForgejo:
    def __init__(self) -> None:
        self.login = "lecta-bot"
        self.calls: list[tuple[str, str]] = []

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/api/v1")
        self.calls.append((request.method, path))
        if request.headers.get("authorization") != f"token {TOKEN}":
            return httpx.Response(401, json={"message": "token is required"})
        body = json.loads(request.content) if request.content else None
        return self.route(request.method, path, body, request)

    def route(self, method: str, path: str, body, request: httpx.Request) -> httpx.Response:  # noqa: ANN001
        if method == "GET" and path == "/user":
            return httpx.Response(200, json={"login": self.login, "id": 1})
        if method == "GET" and path == "/version":
            return httpx.Response(200, json={"version": "17.0.2"})
        return httpx.Response(404, json={"message": "not found"})
