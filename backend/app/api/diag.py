"""Diagnostics used by the smoke tests to verify the frontend proxy end to end:
SSE streaming, WebSocket upgrade and large streaming uploads (all private)."""

from __future__ import annotations

import asyncio
import hashlib

from fastapi import APIRouter, Depends, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import StreamingResponse

from ..security.auth import has_role, require_admin

router = APIRouter(prefix="/diag")


@router.get("/sse", dependencies=[Depends(require_admin)])
async def sse(n: int = 3) -> StreamingResponse:
    async def gen():
        for i in range(min(n, 20)):
            yield f"event: tick\ndata: {i}\n\n"
            await asyncio.sleep(0.3)

    return StreamingResponse(gen(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})


@router.post("/upload", dependencies=[Depends(require_admin)])
async def upload(request: Request) -> dict:
    """Consume the body as a stream (never buffered) and report size + sha256."""
    h = hashlib.sha256()
    size = 0
    async for chunk in request.stream():
        size += len(chunk)
        h.update(chunk)
    return {"size": size, "sha256": h.hexdigest()}


@router.websocket("/ws")
async def ws(websocket: WebSocket) -> None:
    # The ASGI guard already rejected anonymous connections before we get here.
    if not has_role(websocket.scope["state"]["auth"].user, "admin"):
        await websocket.close(code=4403)
        return
    await websocket.accept()
    try:
        while True:
            msg = await websocket.receive_text()
            await websocket.send_text(f"echo:{msg}")
    except WebSocketDisconnect:
        return
