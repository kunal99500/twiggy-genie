"""Wake group members after a committed change, including edits through MCP."""

import asyncio
from collections import defaultdict
from threading import Lock
from uuid import UUID

from sqlalchemy import event
from sqlalchemy.orm import Session

from app.models import Cart, GroupOrder, UserProfile


_subscribers: dict[UUID, set[tuple[asyncio.AbstractEventLoop, asyncio.Event]]] = defaultdict(set)
_guard = Lock()


@event.listens_for(Session, "after_flush")
def record_changes(db, _context):
    for row in db.new.union(db.dirty):
        if isinstance(row, (Cart, UserProfile)):
            owner_id = row.user_id
        elif isinstance(row, GroupOrder):
            owner_id = row.owner_id
        else:
            continue
        db.info.setdefault("group_changes", set()).add(owner_id)


@event.listens_for(Session, "after_rollback")
def clear_changes(db):
    db.info.pop("group_changes", None)


@event.listens_for(Session, "after_commit")
def notify_members(db):
    for owner_id in db.info.pop("group_changes", ()):
        with _guard:
            listeners = tuple(_subscribers.get(owner_id, ()))
        for loop, wake in listeners:
            if not loop.is_closed():
                loop.call_soon_threadsafe(wake.set)


async def group_events(owner_id: UUID):
    loop = asyncio.get_running_loop()
    wake = asyncio.Event()
    listener = (loop, wake)
    with _guard:
        _subscribers[owner_id].add(listener)
    try:
        # Recheck on connection and periodically for expiry and other workers.
        while True:
            wake.clear()
            yield {"event": "refresh", "data": "{}"}
            try:
                await asyncio.wait_for(wake.wait(), timeout=15)
            except asyncio.TimeoutError:
                pass
    finally:
        with _guard:
            _subscribers[owner_id].discard(listener)
            if not _subscribers[owner_id]:
                del _subscribers[owner_id]
