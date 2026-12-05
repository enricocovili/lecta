"""API routers. `extra_routers` lists the routers added after milestone 1."""

from __future__ import annotations

from fastapi import APIRouter


def extra_routers() -> list[APIRouter]:
    from . import chat, costs, editor, invites, labs, lessons, passkeys, preview, providers, search, settings, shared, users

    return [
        editor.router, settings.router, providers.router, costs.router,
        chat.router, search.router,
        preview.router, lessons.router, lessons.shares_router, labs.router, shared.router, passkeys.router, settings.template_router,
        invites.admin_router, invites.router, users.router,
    ]
