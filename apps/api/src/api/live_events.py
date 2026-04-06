from __future__ import annotations

from weakref import WeakSet

from fastapi import WebSocket

from src.schemas.session import OutboundEvent

active_sockets: WeakSet[WebSocket] = WeakSet()


async def broadcast_event(event: OutboundEvent) -> None:
    dead_sockets: list[WebSocket] = []
    for socket in list(active_sockets):
        try:
            await socket.send_json(event.model_dump(mode="json"))
        except Exception:
            dead_sockets.append(socket)
    for socket in dead_sockets:
        active_sockets.discard(socket)
