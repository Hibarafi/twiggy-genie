"""Background order-status lifecycle simulator."""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone

from app.core.config import settings
from app.db.session import SessionLocal
from app.models.food import Order

ORDER_LIFECYCLE: tuple[str, ...] = (
    "PLACED",
    "ACCEPTED",
    "PREPARING",
    "OUT_FOR_DELIVERY",
    "DELIVERED",
)

CANCELLABLE_STATUSES: frozenset[str] = frozenset({"PLACED", "ACCEPTED"})

_ACTIVE_TASKS: dict[int, asyncio.Task[None]] = {}


async def _advance_order(order_id: int, step_seconds: float) -> None:
    """Advance an order through the delivery lifecycle unless cancelled."""
    try:
        for next_status in ORDER_LIFECYCLE[1:]:
            await asyncio.sleep(step_seconds)
            db = SessionLocal()
            try:
                order = db.query(Order).filter(Order.id == order_id).first()
                if order is None or order.status in {"CANCELLED", "DELIVERED"}:
                    return
                order.status = next_status
                order.updated_at = datetime.now(timezone.utc)
                db.commit()
            finally:
                db.close()
    except asyncio.CancelledError:
        return
    finally:
        _ACTIVE_TASKS.pop(order_id, None)


def schedule_order_progression(order_id: int) -> None:
    """Start a background task to simulate order progression if an event loop is running."""
    step_seconds = settings.order_simulator_step_seconds
    if step_seconds <= 0:
        return
    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return

    existing = _ACTIVE_TASKS.get(order_id)
    if existing is not None and not existing.done():
        existing.cancel()

    task = loop.create_task(_advance_order(order_id, step_seconds))
    _ACTIVE_TASKS[order_id] = task


def cancel_order_progression(order_id: int) -> None:
    """Cancel any active background progression task for an order."""
    task = _ACTIVE_TASKS.pop(order_id, None)
    if task is not None and not task.done():
        task.cancel()
