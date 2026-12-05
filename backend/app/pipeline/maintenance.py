"""Housekeeping run by the backend when it starts."""

from __future__ import annotations

import asyncio
import logging
import shutil

from ..config import config

log = logging.getLogger("lecta.maintenance")


def remove_audit_copies() -> None:
    """Older versions kept copies of every request under data/audit; they are no longer used."""
    d = config.data_dir / "audit"
    if d.is_dir():
        shutil.rmtree(d, ignore_errors=True)
        log.info("removed the old audit payload copies")


async def run() -> None:
    await asyncio.to_thread(remove_audit_copies)
