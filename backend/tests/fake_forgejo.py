"""An in-memory Forgejo for the tests: the few API calls Lecta makes, through an httpx.MockTransport.

Repositories hold their files as {path: bytes}; a file matched by `*.pdf filter=lfs` in the `.gitattributes` that was in the
branch *before* the commit is kept as an LFS pointer (as Forgejo's files API does), its real bytes in `lfs`.
"""

from __future__ import annotations

import base64
import hashlib
import json
import re
import uuid

import httpx

TOKEN = "forgejo-test-token"


def blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def pointer(data: bytes) -> bytes:
    return f"version https://git-lfs.github.com/spec/v1\noid sha256:{hashlib.sha256(data).hexdigest()}\nsize {len(data)}\n".encode()


class Repo:
    def __init__(self, full_name: str, push: bool = True):
        self.full_name = full_name
        self.files: dict[str, bytes] = {}  # what git stores (pointers for LFS files)
        self.lfs: dict[str, bytes] = {}  # path -> real bytes of an LFS file
        self.commits: list[dict] = []
        self.releases: list[dict] = []  # newest last
        self.push = push

    def lfs_on(self) -> bool:
        text = self.files.get(".gitattributes", b"").decode()
        return any(line.split()[:2] == ["*.pdf", "filter=lfs"] for line in text.splitlines() if line.strip())

    def info(self) -> dict:
        return {
            "full_name": self.full_name, "name": self.full_name.split("/")[1], "owner": {"login": self.full_name.split("/")[0]},
            "default_branch": "main", "empty": not self.commits, "private": True, "permissions": {"push": self.push, "pull": True},
            "html_url": f"https://git.example.com/{self.full_name}",
        }


class FakeForgejo:
    def __init__(self) -> None:
        self.login = "lecta-bot"
        self.orgs = {"appunti"}
        self.repos: dict[str, Repo] = {}
        self.calls: list[tuple[str, str]] = []
        self.hooks: dict[str, list[dict]] = {}
        self.attachments: dict[str, bytes] = {}  # uuid -> a release file's bytes

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def add_repo(self, full_name: str, push: bool = True) -> Repo:
        self.repos[full_name] = Repo(full_name, push)
        return self.repos[full_name]

    # ---- as a classmate would: a commit made outside Lecta
    def commit(self, full_name: str, files: dict[str, bytes], message: str = "a mano") -> None:
        r = self.repos[full_name]
        lfs = r.lfs_on()
        for path, data in files.items():
            if lfs and path.endswith(".pdf"):
                r.lfs[path] = data
                r.files[path] = pointer(data)
            else:
                r.files[path] = data
        sha = hashlib.sha1(json.dumps([message, len(r.commits)]).encode()).hexdigest()
        r.commits.append({"message": message, "files": sorted(files), "author": {"name": "compagno"}, "sha": sha})

    # ---- as the dispensa workflow would: a release with files
    def release(self, full_name: str, tag: str, files: dict[str, bytes], *, draft: bool = False, prerelease: bool = False, body: str = "") -> dict:
        r = self.repos[full_name]
        rid = sum(len(x.releases) for x in self.repos.values()) + 1
        assets = []
        for name, data in files.items():
            u = str(uuid.uuid4())
            self.attachments[u] = data
            assets.append({"id": rid * 100 + len(assets), "name": name, "size": len(data), "uuid": u,
                           "browser_download_url": f"https://git.example.com/{full_name}/releases/download/{tag}/{name}"})
        rel = {"id": rid, "tag_name": tag, "name": f"Dispensa {tag}", "body": body, "draft": draft, "prerelease": prerelease,
               "created_at": f"2026-12-0{rid}T10:00:00Z", "published_at": f"2026-12-0{rid}T10:00:00Z", "assets": assets}
        r.releases.append(rel)
        return rel

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path.removeprefix("/api/v1")
        self.calls.append((request.method, path))
        if request.headers.get("authorization") != f"token {TOKEN}":
            if path.startswith("/attachments/"):  # the web side sends whoever isn't signed in to the sign-in page
                return httpx.Response(303, headers={"location": "/user/login"})
            return httpx.Response(401, json={"message": "token is required"})
        if request.method == "GET" and path.startswith("/attachments/"):
            data = self.attachments.get(path.removeprefix("/attachments/"))
            return httpx.Response(200, content=data, headers={"content-type": "application/pdf"}) if data is not None else httpx.Response(404)
        body = json.loads(request.content) if request.content else None
        return self.route(request.method, path, body, request)

    def route(self, method: str, path: str, body, request: httpx.Request) -> httpx.Response:  # noqa: ANN001, C901
        if method == "GET" and path == "/user":
            return httpx.Response(200, json={"login": self.login, "id": 1})
        if method == "GET" and path == "/version":
            return httpx.Response(200, json={"version": "17.0.2"})
        if method == "POST" and (path == "/user/repos" or re.fullmatch(r"/orgs/[^/]+/repos", path)):
            owner = self.login if path == "/user/repos" else path.split("/")[2]
            if owner not in self.orgs and owner != self.login:
                return httpx.Response(404, json={"message": "org not found"})
            full = f"{owner}/{body['name']}"
            if full in self.repos:
                return httpx.Response(409, json={"message": "repository already exists"})
            return httpx.Response(201, json=self.add_repo(full).info())
        m = re.fullmatch(r"/repos/([^/]+)/([^/]+)(/.*)?", path)
        if not m or f"{m[1]}/{m[2]}" not in self.repos:
            return httpx.Response(404, json={"message": "not found"})
        repo, rest = self.repos[f"{m[1]}/{m[2]}"], m[3] or ""
        if method == "GET" and rest == "":
            return httpx.Response(200, json=repo.info())
        if method == "GET" and rest.startswith("/contents"):
            return self.get_contents(repo, rest.removeprefix("/contents").lstrip("/"))
        if method == "POST" and rest == "/contents":
            return self.change(repo, body)
        if method == "GET" and rest.startswith("/media/"):
            p = rest.removeprefix("/media/")
            if p not in repo.files:
                return httpx.Response(404, json={"message": "not found"})
            return httpx.Response(200, content=repo.lfs.get(p, repo.files[p]))
        if method == "GET" and rest == "/releases/latest":
            published = [x for x in repo.releases if not x["draft"] and not x["prerelease"]]
            return httpx.Response(200, json=published[-1]) if published else httpx.Response(404, json={"message": "not found"})
        if method == "GET" and rest == "/commits":
            p = request.url.params.get("path")
            hits = [c for c in reversed(repo.commits) if not p or p in c["files"]]
            if not repo.commits:
                return httpx.Response(409, json={"message": "empty"})
            return httpx.Response(200, json=[{"sha": c["sha"], "commit": {"message": c["message"], "author": {"date": "2026-12-01T09:00:00Z"}}} for c in hits[:1]])
        if rest == "/hooks" and method == "GET":
            return httpx.Response(200, json=self.hooks.get(repo.full_name, []))
        if rest == "/hooks" and method == "POST":
            hook = {"id": len(self.hooks.get(repo.full_name, [])) + 1, **body}
            self.hooks.setdefault(repo.full_name, []).append(hook)
            return httpx.Response(201, json=hook)
        return httpx.Response(404, json={"message": "not found"})

    def _entry(self, repo: Repo, path: str, with_content: bool) -> dict:
        data = repo.files[path]
        out = {"name": path.rsplit("/", 1)[-1], "path": path, "sha": blob_sha(data), "type": "file", "size": len(repo.lfs.get(path, data))}
        if with_content:
            out["content"] = base64.b64encode(data).decode()
            out["encoding"] = "base64"
        return out

    def get_contents(self, repo: Repo, path: str) -> httpx.Response:
        if not repo.commits:
            return httpx.Response(404, json={"message": "empty"})
        if path in repo.files:
            return httpx.Response(200, json=self._entry(repo, path, True))
        prefix = path + "/" if path else ""
        children: dict[str, dict] = {}
        for p in repo.files:
            if p.startswith(prefix):
                head, _, tail = p[len(prefix):].partition("/")
                if tail:
                    children.setdefault(head, {"name": head, "path": prefix + head, "type": "dir", "sha": "0" * 40, "size": 0})
                else:
                    children[head] = self._entry(repo, p, False)
        if not children:
            return httpx.Response(404, json={"message": "not found"})
        return httpx.Response(200, json=sorted(children.values(), key=lambda e: e["name"]))

    def change(self, repo: Repo, body: dict) -> httpx.Response:
        if not repo.push:
            return httpx.Response(403, json={"message": "no write access"})
        if not repo.commits and not body.get("new_branch"):
            return httpx.Response(404, json={"message": "branch does not exist"})
        lfs = repo.lfs_on()  # as it was before this commit
        for f in body["files"]:
            p, op = f["path"], f["operation"]
            if op in ("update", "delete") and (p not in repo.files or blob_sha(repo.files[p]) != f.get("sha")):
                return httpx.Response(409, json={"message": f"sha does not match [given: {f.get('sha')}]"})
            if op == "create" and p in repo.files:
                return httpx.Response(422, json={"message": "file already exists"})
        for f in body["files"]:
            p, op = f["path"], f["operation"]
            if op == "delete":
                repo.files.pop(p, None)
                repo.lfs.pop(p, None)
                continue
            data = base64.b64decode(f["content"])
            if lfs and p.endswith(".pdf"):
                repo.lfs[p] = data
                repo.files[p] = pointer(data)
            else:
                repo.lfs.pop(p, None)
                repo.files[p] = data
        sha = hashlib.sha1(json.dumps([body["message"], len(repo.commits)]).encode()).hexdigest()
        repo.commits.append({"message": body["message"], "files": [f["path"] for f in body["files"]], "author": body.get("author"), "sha": sha})
        return httpx.Response(201, json={
            "commit": {"sha": sha, "html_url": f"https://git.example.com/{repo.full_name}/commit/{sha}"},
            "files": [self._entry(repo, f["path"], False) for f in body["files"] if f["operation"] != "delete"],
        })
