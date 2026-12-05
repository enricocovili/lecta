"""API routers. `extra_routers` lists the routers added after milestone 1."""

from __future__ import annotations

from fastapi import APIRouter


def extra_routers() -> list[APIRouter]:
    from . import chat, costs, forgejo, invites, labs, lessons, passkeys, providers, repo, search, settings, shared, users

    return [
        settings.router, providers.router, costs.router,
        chat.router, search.router,
        lessons.router, lessons.shares_router, labs.router, shared.router, passkeys.router,
        invites.admin_router, invites.router, users.router, forgejo.router, repo.router, repo.hook_router,
    ]
