"""Поток обновлений состояния через WebSocket."""

from __future__ import annotations

import asyncio
import contextlib
import logging

from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from ...services.pipeline import get_engine

log = logging.getLogger(__name__)
router = APIRouter(tags=["stream"])


class ConnectionManager:
    """Набор активных клиентов и мост к синхронному конвейеру."""

    def __init__(self) -> None:
        self._clients: set[WebSocket] = set()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._queue: asyncio.Queue[dict] | None = None
        self._subscribed = False

    def bind(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        if self._queue is None:
            self._queue = asyncio.Queue(maxsize=1000)
        if not self._subscribed:
            get_engine().subscribe(self._on_engine_event)
            self._subscribed = True

    def _on_engine_event(self, payload: dict) -> None:
        """Вызывается из потока конвейера — перекладываем в очередь событий."""

        if self._loop is None or self._queue is None:
            return
        with contextlib.suppress(RuntimeError):
            self._loop.call_soon_threadsafe(self._push, payload)

    def _push(self, payload: dict) -> None:
        if self._queue is None:
            return
        with contextlib.suppress(asyncio.QueueFull):
            self._queue.put_nowait(payload)

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        self.bind(asyncio.get_running_loop())
        self._clients.add(websocket)
        await websocket.send_json({"type": "hello", "states": get_engine().all_states()})

    def disconnect(self, websocket: WebSocket) -> None:
        self._clients.discard(websocket)

    async def broadcast_loop(self, websocket: WebSocket) -> None:
        """Пересылает клиенту события конвейера."""

        assert self._queue is not None
        while True:
            payload = await self._queue.get()
            await websocket.send_json(payload)


manager = ConnectionManager()


@router.websocket("/stream")
async def stream(websocket: WebSocket) -> None:
    await manager.connect(websocket)
    try:
        sender = asyncio.create_task(manager.broadcast_loop(websocket))
        try:
            while True:
                # клиент может присылать ping; держим соединение живым
                await websocket.receive_text()
        finally:
            sender.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await sender
    except WebSocketDisconnect:
        pass
    finally:
        manager.disconnect(websocket)
