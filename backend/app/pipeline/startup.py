"""Tasks started once when the worker starts."""

from __future__ import annotations

import asyncio


async def on_worker_start(worker) -> None:  # noqa: ANN001
    from . import maintenance

    tasks = [asyncio.create_task(maintenance.run())]
    try:
        await asyncio.gather(*tasks)
    finally:
        for t in tasks:
            t.cancel()
