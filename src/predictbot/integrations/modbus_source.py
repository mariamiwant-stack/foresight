"""Источник данных Modbus TCP.

Читает регистры хранения и входные регистры, интерпретируя значения как
целые числа со знаком, числа с плавающей точкой одинарной точности и
битовые поля. Библиотека ``pymodbus`` подключается опционально.
"""

from __future__ import annotations

import asyncio
import logging
import struct
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import AsyncIterator

from ..domain import Quality, SampleBatch
from .base import BaseSource, TagMapping

log = logging.getLogger(__name__)


@dataclass
class RegisterMapping(TagMapping):
    """Расширение тега адресом регистра и типом данных."""

    register: int = 0
    dtype: str = "int16"  # int16 | uint16 | float32 | bool
    scale: float = 1.0
    offset: float = 0.0


class ModbusSource(BaseSource):
    """Периодический опрос регистров ПЛК."""

    name = "modbus"

    def __init__(
        self,
        equipment_code: str,
        mappings: list[TagMapping],
        host: str = "127.0.0.1",
        port: int = 502,
        unit_id: int = 1,
        period_ms: int = 1000,
    ) -> None:
        super().__init__(equipment_code, mappings)
        self.host = host
        self.port = port
        self.unit_id = unit_id
        self.period_ms = period_ms

    async def stream(self) -> AsyncIterator[SampleBatch]:
        try:
            from pymodbus.client import AsyncModbusTcpClient
        except ImportError as exc:  # pragma: no cover - зависит от окружения
            raise RuntimeError("для Modbus установите пакет pymodbus") from exc

        client = AsyncModbusTcpClient(self.host, port=self.port)
        await client.connect()
        log.info("Modbus подключён: %s:%s", self.host, self.port)

        try:
            while True:
                values: dict[str, float] = {}
                for channel, mapping in self.mappings.items():
                    register = getattr(mapping, "register", None)
                    if register is None:
                        continue
                    count = 2 if getattr(mapping, "dtype", "int16") == "float32" else 1
                    try:
                        response = await client.read_holding_registers(register, count=count, slave=self.unit_id)
                        if response.isError():
                            self.stats.errors += 1
                            continue
                        values[channel] = self._decode(response.registers, getattr(mapping, "dtype", "int16"))
                    except Exception as exc:  # pragma: no cover - сетевые ошибки
                        self.stats.errors += 1
                        self.stats.last_error = str(exc)

                if values:
                    yield self.build_batch(values, ts=datetime.now(tz=timezone.utc))
                await asyncio.sleep(self.period_ms / 1000.0)
        finally:
            client.close()

    @staticmethod
    def _decode(registers: list[int], dtype: str) -> float:
        if dtype == "float32" and len(registers) >= 2:
            raw = struct.pack(">HH", registers[0], registers[1])
            return float(struct.unpack(">f", raw)[0])
        if dtype == "bool":
            return float(registers[0] & 1)
        if dtype == "uint16":
            return float(registers[0])
        value = registers[0]
        return float(value - 65536 if value > 32767 else value)
