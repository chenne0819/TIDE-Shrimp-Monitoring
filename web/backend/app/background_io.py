"""Run blocking work that owns resources until its cooperative cancellation finishes."""
import asyncio
from threading import Event

from anyio import CancelScope


async def run_cancellable_io(function, *args):
    cancelled = Event()
    task = asyncio.create_task(asyncio.to_thread(function, *args, cancelled))
    try:
        return await asyncio.shield(task)
    except asyncio.CancelledError:
        cancelled.set()
        # Both a request cancel scope and repeated Task.cancel() calls can fire
        # while the worker is closing a file, rolling back, or reaping a process.
        with CancelScope(shield=True):
            while not task.done():
                try:
                    await asyncio.shield(task)
                except asyncio.CancelledError:
                    continue
                except Exception:
                    break
        if not task.cancelled():
            task.exception()
        raise
