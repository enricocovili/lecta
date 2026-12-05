"""Forgejo: the git server the courses' notes go to (one repository per course, docs/REPOSITORY.md).

The connection is set from Settings → Repository Git: the address the backend reaches Forgejo at, the address people open
(for the links), who new repositories belong to, and an access token of the account Lecta writes with. The token is stored
encrypted (appsecrets) and never sent back to the browser. Not an AI provider: these calls don't go through the egress gate.
"""

from __future__ import annotations

import base64
import secrets
from typing import Any
from urllib.parse import quote, urlsplit

import httpx
from pydantic import BaseModel
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from .. import appsecrets
from ..models import Setting

KEY = "forgejo"  # the settings row; not one of services/settings.SECTIONS, so the generic settings API never shows the token
TIMEOUT = 120.0


class ForgejoConfig(BaseModel):
    url: str = ""  # how the backend reaches Forgejo, e.g. http://forgejo:3000
    public_url: str = ""  # what people open, e.g. https://git.example.com ("" = url)
    owner: str = ""  # user or organisation new repositories go under ("" = the token's account)
    token_enc: str | None = None
    hook_secret: str = ""  # signs the webhooks Forgejo sends (made on the first save)
    hook_url: str = ""  # where Forgejo reaches Lecta's webhook, e.g. http://lecta-frontend:4321 ("" = no webhook, import by hand)

    @property
    def ready(self) -> bool:
        return bool(self.url and self.token_enc)

    def link(self, path: str = "") -> str:
        base = (self.public_url or self.url).rstrip("/")
        return f"{base}/{path.lstrip('/')}" if path else base


class ForgejoError(RuntimeError):
    """Forgejo answered with an error, or couldn't be reached (`status` 0)."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status


def clean_url(value: str) -> str:
    """An http(s) address without trailing slash, query or credentials; ValueError otherwise."""
    value = value.strip().rstrip("/")
    if not value:
        return ""
    parts = urlsplit(value)
    if parts.scheme not in ("http", "https") or not parts.hostname or parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("indirizzo non valido: serve http(s)://host[:porta]")
    return value


async def get_config(db: AsyncSession) -> ForgejoConfig:
    row = await db.get(Setting, KEY)
    return ForgejoConfig.model_validate(row.value if row and isinstance(row.value, dict) else {})


async def save_config(db: AsyncSession, *, url: str, public_url: str, owner: str, token: str | None, hook_url: str = "") -> ForgejoConfig:
    """`token`: None keeps the stored one, "" removes it."""
    cfg = await get_config(db)
    cfg.url, cfg.public_url, cfg.owner, cfg.hook_url = clean_url(url), clean_url(public_url), owner.strip(), clean_url(hook_url)
    if token is not None:
        cfg.token_enc = appsecrets.encrypt(token.strip()) if token.strip() else None
    if not cfg.hook_secret:
        cfg.hook_secret = secrets.token_urlsafe(32)
    stmt = insert(Setting).values(key=KEY, value=cfg.model_dump(mode="json"))
    await db.execute(stmt.on_conflict_do_update(index_elements=[Setting.key], set_={"value": stmt.excluded.value}))
    await db.commit()
    return cfg


def public_view(cfg: ForgejoConfig) -> dict[str, Any]:
    return {"url": cfg.url, "public_url": cfg.public_url, "owner": cfg.owner, "hook_url": cfg.hook_url, "has_token": bool(cfg.token_enc)}


HOOK_PATH = "/api/public/forgejo/hook"


def hook_target(cfg: ForgejoConfig) -> str | None:
    return cfg.hook_url.rstrip("/") + HOOK_PATH if cfg.hook_url else None


# --------------------------------------------------------------------------- the client

# Tests put an httpx.MockTransport here.
transport: httpx.AsyncBaseTransport | None = None


def _path(*segments: str) -> str:
    return "/".join(quote(s, safe="") for s in segments)


def repo_path(full_name: str) -> str:
    owner, _, name = full_name.partition("/")
    return _path(owner, name)


def file_path(path: str) -> str:
    return "/".join(quote(s, safe="") for s in path.split("/"))


class Client:
    def __init__(self, cfg: ForgejoConfig):
        if not cfg.ready:
            raise ForgejoError(0, "Forgejo non è configurato (Impostazioni → Repository Git)")
        self.cfg = cfg
        self.base = cfg.url.rstrip("/") + "/api/v1"
        self.token = appsecrets.decrypt(cfg.token_enc) or ""

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=TIMEOUT, trust_env=False, follow_redirects=False, transport=transport,
            headers={"Authorization": f"token {self.token}", "Accept": "application/json"},
        )

    async def request(self, method: str, path: str, *, json: Any = None, params: dict[str, Any] | None = None, missing_ok: bool = False) -> Any:
        """The JSON answer; None for 404 when `missing_ok` (and for an empty answer)."""
        try:
            async with self._client() as c:
                r = await c.request(method, self.base + path, json=json, params=params)
        except httpx.HTTPError as e:
            raise ForgejoError(0, f"Forgejo non raggiungibile: {e.__class__.__name__}") from e
        if r.status_code == 404 and missing_ok:
            return None
        if r.status_code >= 400:
            try:
                msg = r.json().get("message") or r.text
            except ValueError:
                msg = r.text
            raise ForgejoError(r.status_code, f"Forgejo ha risposto {r.status_code}: {str(msg)[:300]}")
        return r.json() if r.content else None

    async def raw(self, path: str) -> bytes:
        return await self._bytes(self.base + path)

    async def _bytes(self, url: str) -> bytes:
        try:
            async with self._client() as c:
                r = await c.get(url)
        except httpx.HTTPError as e:
            raise ForgejoError(0, f"Forgejo non raggiungibile: {e.__class__.__name__}") from e
        if r.status_code >= 300:  # a redirect is the sign-in page: the token can't read it
            raise ForgejoError(r.status_code, f"Forgejo ha risposto {r.status_code}")
        return r.content

    # ---- account and repositories

    async def me(self) -> dict[str, Any]:
        return await self.request("GET", "/user")

    async def version(self) -> str:
        return (await self.request("GET", "/version") or {}).get("version", "")

    async def get_repo(self, full_name: str) -> dict[str, Any] | None:
        return await self.request("GET", f"/repos/{repo_path(full_name)}", missing_ok=True)

    async def create_repo(self, name: str, description: str) -> dict[str, Any]:
        """A new private repository under the configured owner (an organisation), or under the token's account."""
        body = {"name": name, "description": description[:255], "private": True, "auto_init": False, "default_branch": "main"}
        me = await self.me()
        owner = self.cfg.owner.strip()
        if owner and owner != me.get("login"):
            return await self.request("POST", f"/orgs/{_path(owner)}/repos", json=body)
        return await self.request("POST", "/user/repos", json=body)

    # ---- files

    async def contents(self, full_name: str, path: str, ref: str | None = None) -> Any:
        """A file ({name, path, sha, size, type…}) or a folder (a list of them); None when missing."""
        p = f"/repos/{repo_path(full_name)}/contents/{file_path(path)}" if path else f"/repos/{repo_path(full_name)}/contents"
        return await self.request("GET", p, params={"ref": ref} if ref else None, missing_ok=True)

    async def media(self, full_name: str, path: str, ref: str | None = None) -> bytes:
        """A file's bytes, the real ones for a file kept in LFS."""
        q = f"?ref={quote(ref, safe='')}" if ref else ""
        return await self.raw(f"/repos/{repo_path(full_name)}/media/{file_path(path)}{q}")

    async def change_files(self, full_name: str, *, branch: str, message: str, files: list[dict[str, Any]], author: dict[str, str] | None = None, new_branch: bool = False) -> dict[str, Any]:
        """One commit with every change: files = [{operation: create|update|delete, path, content (bytes), sha (update/delete)}]."""
        out = []
        for f in files:
            item = {"operation": f["operation"], "path": f["path"]}
            if "content" in f:
                item["content"] = base64.b64encode(f["content"]).decode()
            if f.get("sha"):
                item["sha"] = f["sha"]
            out.append(item)
        body: dict[str, Any] = {"message": message, "files": out, "branch": branch}
        if new_branch:  # the first commit of an empty repository makes its branch
            body["new_branch"] = branch
        if author:
            body["author"] = author
        return await self.request("POST", f"/repos/{repo_path(full_name)}/contents", json=body)

    async def last_commit(self, full_name: str, path: str) -> dict[str, Any] | None:
        """The last commit that changed `path` on the default branch."""
        out = await self.request("GET", f"/repos/{repo_path(full_name)}/commits", params={"path": path, "limit": 1, "stat": "false"}, missing_ok=True)
        return out[0] if out else None

    # ---- releases

    async def latest_release(self, full_name: str) -> dict[str, Any] | None:
        """The newest release that is neither a draft nor a pre-release, with its files (`assets`); None when there is none."""
        return await self.request("GET", f"/repos/{repo_path(full_name)}/releases/latest", missing_ok=True)

    async def attachment(self, uuid: str) -> bytes:
        """A release file's bytes. The API only describes it: the file itself is on the web side, which takes the token too."""
        return await self._bytes(f"{self.cfg.url.rstrip('/')}/attachments/{quote(uuid, safe='')}")

    # ---- webhooks

    async def hooks(self, full_name: str) -> list[dict[str, Any]]:
        return await self.request("GET", f"/repos/{repo_path(full_name)}/hooks") or []

    async def create_hook(self, full_name: str, url: str, secret: str) -> dict[str, Any]:
        body = {
            "type": "forgejo", "active": True, "events": ["push"], "branch_filter": "*",
            "config": {"url": url, "content_type": "json", "secret": secret},
        }
        return await self.request("POST", f"/repos/{repo_path(full_name)}/hooks", json=body)
