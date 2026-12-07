"""Тесты интеграций: сопоставление тегов и импорт CSV."""

from __future__ import annotations

from datetime import timezone

from predictbot.integrations.base import TagMapping, load_mappings
from predictbot.integrations.csv_import import CsvImporter


def test_tag_mapping_conversion():
    mapping = TagMapping(channel="vib_x", address="ns=4;s=VibX", scale=0.0039, offset=0.0)
    assert abs(mapping.convert(100) - 0.39) < 1e-9


def test_load_mappings_from_config():
    mappings = load_mappings("config/tags.robot01.yaml")
    assert len(mappings) >= 6
    assert {m.channel for m in mappings} >= {"vib_x", "vib_y", "vib_z", "current"}


def test_csv_import_reads_values(tmp_path):
    path = tmp_path / "data.csv"
    path.write_text(
        "ts;vib_x;vib_y;vib_z;current;temp_motor;temp_gear\n"
        "2026-01-01T00:00:00+00:00;0,21;0,19;0,24;4,1;55,2;48,4\n"
        "2026-01-01T00:00:01+00:00;0,22;;0,25;4,2;55,3;48,5\n",
        encoding="utf-8",
    )
    importer = CsvImporter("robot-01")
    batches = list(importer.read(path))
    assert len(batches) == 2
    assert abs(batches[0].values["vib_x"] - 0.21) < 1e-9
    assert "vib_y" not in batches[1].values
    assert batches[0].ts.tzinfo == timezone.utc


def test_csv_import_counts_errors(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("ts;vib_z\nnot-a-date;0,3\n", encoding="utf-8")
    result = CsvImporter("robot-01").import_file(path, lambda batch: None)
    assert result.accepted == 0
    assert result.total == 0
