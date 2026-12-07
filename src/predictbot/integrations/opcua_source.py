"""Источник данных OPC UA.

Реализует подписки (monitored items) вместо циклического опроса: сервер сам
уведомляет об изменениях, что снижает нагрузку на контроллер робота.
Библиотека ``asyncua`` подключается опционально.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timezone
from typing import AsyncIterator

from ..domain import Quality, SampleBatch
from .base import BaseSource, TagMapping

log = logging.getLogger(__name__)


class OpcUaSource(BaseSource):
    """Клиент OPC UA с подпиской на узлы."""

    name = "opcua"

    def __init__(
        self,
        equipment_code: str,
        mappings: list[TagMapping],
        endpoint: str = "opc.tcp://localhost:4840",
        policy: str = "Basic256Sha256",
        username: str | None = None,
        password: str | None = None,
        sampling_ms: int = 100,
        publishing_ms: int = 200,
        queue_size: int = 10_000,
    ) -> None:
        super().__init__(equipment_code, mappings)
        self.endpoint = endpoint
        self.policy = policy
        self.username = username
        self.password = password
        self.sampling_ms = sampling_ms
        self.publishing_ms = publishing_ms
        self._queue: asyncio.Queue[SampleBatch] = asyncio.Queue(maxsize=queue_size)

    # ------------------------------------------------------------------ #
    def _handler(self, channel: str):
        def handler(node, value, data) -> None:  # pragma: no cover - сетевой колбэк
            raw = value.value.Value if hasattr(value, "value") else value
            status = getattr(value, "StatusCode", None)
            quality = Quality.GOOD
            if status is not None and hasattr(status, "name") and status.name != "Good":
                quality = Quality.UNCERTAIN if "Uncertain" in status.name else Quality.BAD
            try:
                numeric = float(raw)
            except (TypeError, ValueError):
                return
            batch = self.build_batch({channel: numeric}, quality=quality)
            try:
                self._queue.put_nowait(batch)
            except asyncio.QueueFull:
                self.stats.errors += 1

        return handler

    async def stream(self) -> AsyncIterator[SampleBatch]:
        try:
            from asyncua import Client
        except ImportError as exc:  # pragma: no cover - зависит от окружения
            raise RuntimeError("для OPC UA установите пакет asyncua") from exc

        client = Client(url=self.endpoint)
        if self.username:
            client.set_user(self.username)
            client.set_password(self.password)

        async with client:
            subscription = await client.create_subscription(self.publishing_ms, self)
            for mapping in self.mappings.values():
                node = client.get_node(mapping.address)
                await subscription.subscribe_data_change(node, self._handler(mapping.channel))
            log.info("OPC UA подключён: %s, узлов %s", self.endpoint, len(self.mappings))

            try:
                while True:
                    batch = await self._queue.get()
                    yield batch
            finally:
                await subscription.delete()


def utc_now() -> datetime:
    return datetime.now(tz=timezone.utc)
