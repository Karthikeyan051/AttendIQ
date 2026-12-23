"""
WebSocket connection manager for the AI Attendance backend.

Maintains a list of active browser connections and broadcasts annotated
JPEG frames together with JSON entity metadata to all of them.

Protocol (per tick):
  1. Text message  → JSON  {"entities": [...], "stats": {...}, "timestamp": "..."}
  2. Binary message → raw JPEG bytes of the annotated frame

The browser is expected to decode message #1 first (entity overlay data) and
then render message #2 as the video frame.
"""

import asyncio
import logging
from fastapi import WebSocket

logger = logging.getLogger(__name__)


class WSManager:
    """Manages all active WebSocket connections and fan-out broadcasts."""

    def __init__(self) -> None:
        self.connections: list[WebSocket] = []

    async def connect(self, ws: WebSocket) -> None:
        """Accept a new WebSocket connection and register it."""
        await ws.accept()
        self.connections.append(ws)
        logger.info("WebSocket connected — total clients: %d", len(self.connections))

    async def disconnect(self, ws: WebSocket) -> None:
        """Remove a disconnected WebSocket from the registry."""
        if ws in self.connections:
            self.connections.remove(ws)
        logger.info("WebSocket disconnected — remaining clients: %d", len(self.connections))

    async def broadcast_frame(self, frame_jpg: bytes, entities_json: str) -> None:
        """
        Broadcast one frame tick to all connected clients concurrently.
        Dead connections are silently removed.
        """
        if not self.connections:
            return

        async def _send(ws: WebSocket) -> bool:
            try:
                await ws.send_text(entities_json)
                await ws.send_bytes(frame_jpg)
                return True
            except Exception:
                return False

        results = await asyncio.gather(*[_send(ws) for ws in list(self.connections)], return_exceptions=True)
        dead = [ws for ws, ok in zip(self.connections, results) if ok is not True]
        for ws in dead:
            await self.disconnect(ws)
