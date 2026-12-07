"""Источник данных по MQTT.

Топики строятся по схеме ``plant/{equipment}/{channel}``. Поддерживается
QoS 1 и TLS; библиотека ``paho-mqtt`` подключается опционально — без неё
источник сообщает об отсутствии зависимости, а остальная система работает.
"""

from __future__ import annotations

import asyncio
import json
import logging
from collections import defaultdict
from datetime import datetime
from typing import AsyncIterator

from ..domain import Quality, SampleBatch
from .base import BaseSource, TagMapping

log = logging.getLogger(__name__)


class MqttSource(BaseSource):
    """Подписка на телеметрию через брокер MQTT."""

    name = "mqtt"

    def __init__(
        self,
        equipment_code: str,
        mappings: list[TagMapping],
        host: str = "localhost",
        port: int = 1883,
        topic_prefix: str = "plant",
        username: str | None = None,
        password: str | None = None,
        tls: bool = False,
        queue_size: int = 10_000,
    ) -> None:
        super().__init__(equipment_code, mappings)
        self.host = host
        self.port = port
        self.topic_prefix = topic_prefix.strip("/")
        self.username = username
        self.password = password
        self.tls = tls
        self._queue: asyncio.Queue[SampleBatch] = asyncio.Queue(maxsize=queue_size)
        self._pending: dict[str, dict] = defaultdict(dict)
        self._loop: asyncio.AbstractEventLoop | None = None

    # ------------------------------------------------------------------ #
    def _topic(self) -> str:
        return f"{self.topic_prefix}/{self.equipment_code}/+"

    def _on_message(self, client, userdata, message) -> None:  # pragma: no cover - сетевой колбэк
        try:
            channel = message.topic.rsplit("/", 1)[-1]
            payload = json.loads(message.payload.decode("utf-8"))
            value = float(payload["value"])
            ts = payload.get("ts")
            quality = Quality(payload.get("quality", 2))
        except Exception as exc:
            self.stats.errors += 1
            self.stats.last_error = str(exc)
            return

        if self._loop is None:
            return
        batch = self.build_batch({channel: value}, ts=_parse_ts(ts), quality=quality)
        self._loop.call_soon_threadsafe(self._put, batch)

    def _put(self, batch: SampleBatch) -> None:
        try:
            self._queue.put_nowait(batch)
        except asyncio.QueueFull:
            self.stats.errors += 1

    # ------------------------------------------------------------------ #
    async def stream(self) -> AsyncIterator[SampleBatch]:
        try:
            import paho.mqtt.client as mqtt
        except ImportError as exc:  # pragma: no cover - зависит от окружения
            raise RuntimeError("для MQTT установите пакет paho-mqtt") from exc

        self._loop = asyncio.get_running_loop()
        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"predictbot-{self.equipment_code}")
        client.on_message = self._on_message
        if self.username:
            client.username_pw_set(self.username, self.password)
        if self.tls:
            client.tls_set()

        client.connect(self.host, self.port, keepalive=30)
        client.subscribe(self._topic(), qos=1)
        client.loop_start()
        log.info("MQTT подключён: %s:%s, топик %s", self.host, self.port, self._topic())

        try:
            while True:
                batch = await self._queue.get()
                yield batch
        finally:
            client.loop_stop()
            client.disconnect()


def _parse_ts(value) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
