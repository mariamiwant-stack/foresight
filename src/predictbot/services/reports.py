"""Формирование отчётов о состоянии оборудования.

Отчёт собирается из базы: сводка по оборудованию, последние прогнозы,
события за период и рекомендации по обслуживанию. Выгружается в HTML
(для печати и просмотра) и в CSV (для Excel).
"""

from __future__ import annotations

import csv
import html
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db.models import Equipment, Event, PredictionRecord
from ..db import repository as repo

REPORTS_DIR = Path("reports")


@dataclass
class ReportResult:
    path: Path
    rows: int


def _fmt(value: float | None, digits: int = 2) -> str:
    if value is None:
        return "—"
    return f"{value:.{digits}f}".replace(".", ",")


def build_daily_report(
    session: Session,
    equipment_code: str | None = None,
    hours: int = 24,
    output_dir: str | Path = REPORTS_DIR,
    fmt: str = "html",
) -> ReportResult:
    """Формирует отчёт за последние ``hours`` часов."""

    since = datetime.now(tz=timezone.utc) - timedelta(hours=hours)
    equipment_rows = repo.equipment_list(session)
    if equipment_code:
        equipment_rows = [row for row in equipment_rows if row["code"] == equipment_code]

    events = repo.events_since(session, since=since, equipment_code=equipment_code, limit=500)

    target = Path(output_dir)
    target.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d-%H%M")

    if fmt == "csv":
        path = target / f"report-{stamp}.csv"
        with path.open("w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh, delimiter=";")
            writer.writerow(["Оборудование", "Модель", "Состояние", "Вероятность", "Ресурс, ч", "Обновлено"])
            for row in equipment_rows:
                writer.writerow([
                    row["code"], row["robot_model"], "Предотказ" if row["state"] else "Норма",
                    _fmt(row["probability"], 3), _fmt(row["rul_hours"], 1), row["updated_at"] or "—",
                ])
            writer.writerow([])
            writer.writerow(["Время", "Оборудование", "Тип", "Важность", "Сообщение"])
            for event in events:
                writer.writerow([event["ts"], event["equipment"], event["kind"], event["severity"], event["message"]])
        return ReportResult(path=path, rows=len(equipment_rows) + len(events))

    path = target / f"report-{stamp}.html"
    rows_html = "\n".join(
        f"<tr><td>{html.escape(row['code'])}</td><td>{html.escape(row['robot_model'])}</td>"
        f"<td class=\"{'bad' if row['state'] else 'ok'}\">{'Предотказ' if row['state'] else 'Норма'}</td>"
        f"<td>{_fmt(row['probability'], 3)}</td><td>{_fmt(row['rul_hours'], 1)}</td>"
        f"<td>{html.escape(row['updated_at'] or '—')}</td></tr>"
        for row in equipment_rows
    )
    events_html = "\n".join(
        f"<tr><td>{html.escape(event['ts'][:19])}</td><td>{html.escape(event['equipment'])}</td>"
        f"<td>{html.escape(event['severity'])}</td><td>{html.escape(event['message'])}</td></tr>"
        for event in events[:100]
    )

    path.write_text(
        f"""<!doctype html><html lang="ru"><head><meta charset="utf-8">
<title>Отчёт PredictBot за {hours} ч</title>
<style>
 body{{font-family:'Segoe UI',Arial,sans-serif;margin:32px;color:#1b2430}}
 h1{{font-size:22px}} h2{{font-size:17px;margin-top:28px}}
 table{{border-collapse:collapse;width:100%;font-size:13px}}
 th,td{{border:1px solid #c6d2de;padding:7px 10px;text-align:left}}
 th{{background:#eaf1f8}}
 .ok{{color:#2e7d57;font-weight:600}} .bad{{color:#c0392b;font-weight:600}}
 .note{{color:#5b6b7b;font-size:12px;margin-top:18px}}
</style></head><body>
<h1>Отчёт о состоянии оборудования</h1>
<p>Период: последние {hours} ч. Сформирован {datetime.now().strftime('%d.%m.%Y %H:%M')}.</p>
<h2>Сводка по оборудованию</h2>
<table><tr><th>Код</th><th>Модель</th><th>Состояние</th><th>Вероятность</th><th>Ресурс, ч</th><th>Обновлено</th></tr>
{rows_html}
</table>
<h2>Журнал событий</h2>
<table><tr><th>Время</th><th>Оборудование</th><th>Важность</th><th>Сообщение</th></tr>
{events_html}
</table>
<p class="note">Отчёт сформирован автоматически системой PredictBot. Ресурс указан по прогнозу модели
на момент последнего расчёта и подлежит уточнению службой главного механика.</p>
</body></html>""",
        encoding="utf-8",
    )
    return ReportResult(path=path, rows=len(equipment_rows) + len(events))


def maintenance_plan(session: Session, horizon_hours: float = 72.0) -> list[dict]:
    """Проект регламента: оборудование, у которого ресурс ниже горизонта."""

    plan = []
    for row in repo.equipment_list(session):
        rul = row["rul_hours"]
        if rul is None:
            continue
        if rul <= horizon_hours:
            plan.append(
                {
                    "code": row["code"],
                    "robot_model": row["robot_model"],
                    "rul_hours": rul,
                    "priority": "высокий" if rul <= 24 else "средний",
                    "action": "внеплановый осмотр узла и замена смазки",
                }
            )
    return sorted(plan, key=lambda item: item["rul_hours"])
