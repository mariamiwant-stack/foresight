"""Сборка пакета документов для регистрации программы для ЭВМ.

Формирует папку «Сборка»: титульный лист листинга, реферат, описание,
листинг исходного кода (с нумерацией страниц) и сведения для заявления.
HTML печатается в PDF headless-браузером Edge.

Запуск:
    python scripts/make_rid_bundle.py [--project .] [--out Сборка]
"""

from __future__ import annotations

import argparse
import html
import shutil
import subprocess
import tempfile
from datetime import date
from pathlib import Path

PROGRAM_NAME = "PredictBot — система предиктивного обслуживания промышленных роботов"
VERSION = "1.0"
YEAR = date.today().year
OWNER = "Федюнин Илья Олегович"
AUTHOR = "Федюнин Илья Олегович"
LANGUAGE = "Python 3.10 (веб-часть — TypeScript/JavaScript)"
OS = "Astra Linux 1.8, Windows 11"
VOLUME_MB = "0,15"

REFERAT = (
    "Программа для ЭВМ «PredictBot» предназначена для мониторинга и предиктивного "
    "обслуживания промышленных роботов. Область применения — машиностроение, "
    "робототехника, техническое обслуживание оборудования. Программа принимает "
    "телеметрию (вибрация, ток, температура) по протоколам OPC UA, MQTT и REST, "
    "рассчитывает 19 диагностических признаков в скользящем окне 1 с, классифицирует "
    "состояние узла ансамблем решающих деревьев, оценивает остаточный ресурс, ведёт "
    "журнал событий, хранит историю за 36 месяцев и предоставляет веб-интерфейс, "
    "REST API и отчёты. Программа реализована на языке Python 3.10 (веб-часть — "
    "TypeScript/JavaScript), объём программы " + VOLUME_MB + " Мб, функционирует под "
    "управлением Astra Linux 1.8 и Windows 11, авторов — 1."
)

CSS = """
@page { size: A4; margin: 18mm 15mm 16mm 20mm; }
* { box-sizing: border-box; }
body { margin: 0; font-family: "Times New Roman", serif; color: #000; }
.page { page-break-after: always; font-size: 12pt; line-height: 1.5; }
.page:last-child { page-break-after: auto; }
.sheet { position: relative; height: 255mm; overflow: hidden; }
h1 { font-size: 16pt; text-align: center; margin: 0 0 8mm; }
h2 { font-size: 13pt; margin: 6mm 0 2mm; }
p { margin: 0 0 3mm; text-align: justify; text-indent: 1.25cm; }
.center { text-align: center; text-indent: 0; }
.small { font-size: 10pt; color: #333; }
.listing { font-family: "Courier New", monospace; font-size: 8.6pt; line-height: 1.28; }
.listing .head { font-weight: bold; margin: 0 0 2mm; }
.foot { position: absolute; bottom: 0; width: 100%; text-align: center; font-size: 9pt; color: #444; }
table { border-collapse: collapse; width: 100%; font-size: 11pt; }
td, th { border: 1px solid #000; padding: 2mm; text-align: left; vertical-align: top; }
"""


def page(body: str, footer: str = "") -> str:
    foot = f'<div class="foot">{html.escape(footer)}</div>' if footer else ""
    return f'<div class="page"><div class="sheet">{body}{foot}</div></div>'


def doc(title: str, pages: list[str]) -> str:
    return (
        "<!doctype html><html lang='ru'><head><meta charset='utf-8'>"
        f"<title>{html.escape(title)}</title><style>{CSS}</style></head><body>"
        + "".join(pages) + "</body></html>"
    )


def title_pages() -> list[str]:
    body = f"""
    <p class="center small">Приложение к заявлению о государственной регистрации<br>программы для ЭВМ</p>
    <h1 style="margin-top:28mm">ЛИСТИНГ ПРОГРАММЫ ДЛЯ ЭВМ</h1>
    <p class="center" style="font-size:14pt;margin-top:14mm"><b>{html.escape(PROGRAM_NAME)}</b></p>
    <p class="center" style="margin-top:4mm">Версия {VERSION}</p>
    <table style="margin-top:22mm">
      <tr><th style="width:38%">Правообладатель</th><td>{html.escape(OWNER)}</td></tr>
      <tr><th>Автор</th><td>{html.escape(AUTHOR)}</td></tr>
      <tr><th>Язык программирования</th><td>{html.escape(LANGUAGE)}</td></tr>
      <tr><th>Операционная система</th><td>{html.escape(OS)}</td></tr>
      <tr><th>Объём программы</th><td>{VOLUME_MB} Мб</td></tr>
      <tr><th>Год создания</th><td>{YEAR}</td></tr>
    </table>
    <p class="center" style="margin-top:40mm">{YEAR}</p>
    """
    return [page(body)]


def referat_pages() -> list[str]:
    body = ("<h1>РЕФЕРАТ</h1>"
            f"<p class='center'><b>{html.escape(PROGRAM_NAME)}</b></p>"
            f"<p>{html.escape(REFERAT)}</p>")
    return [page(body, "Реферат")]


def description_pages() -> list[str]:
    p1 = f"""
    <h1>ОПИСАНИЕ ПРОГРАММЫ ДЛЯ ЭВМ</h1>
    <p class="center"><b>{html.escape(PROGRAM_NAME)}</b>, версия {VERSION}</p>
    <h2>1. Назначение</h2>
    <p>Программа предназначена для непрерывного мониторинга технического состояния
    промышленных роботов, прогнозирования отказов узлов и планирования технического
    обслуживания по фактическому состоянию оборудования.</p>
    <h2>2. Область применения</h2>
    <p>Машиностроение, автомобилестроение, электротехника, робототехника; участки,
    оснащённые промышленными роботами с числовым программным управлением.</p>
    <h2>3. Функциональные возможности</h2>
    <p>Приём телеметрии по протоколам OPC UA (подписки), MQTT и REST; приведение
    данных к единой модели тега; расчёт 19 диагностических признаков (RMS, пик-фактор,
    эксцесс, асимметрия по трём осям, доминирующая частота, энергия полосы, ток,
    температуры); классификация состояния узла ансамблем решающих деревьев;
    оценка остаточного ресурса; журнал событий с подавлением дребезга; хранение
    истории за 36 месяцев; веб-интерфейс и REST API; формирование отчётов.</p>
    """
    p2 = f"""
    <h2>4. Архитектура</h2>
    <p>Пятиуровневая архитектура: сбор данных, транспорт, обработка, хранение,
    представление. Программные модули: приём и нормализация, расчёт признаков,
    прогнозирование, детектор событий, REST API, веб-клиент.</p>
    <h2>5. Технические требования</h2>
    <p>Процессор x86-64 или ARM64, 4 ГБ оперативной памяти, 10 ГБ дискового
    пространства; PostgreSQL 12 и выше либо SQLite; операционная система
    Astra Linux 1.8 или Windows 11; браузер с поддержкой WebSocket.</p>
    <h2>6. Состав</h2>
    <p>Исходный код на языке Python (около 4 тысяч строк), веб-интерфейс на
    TypeScript/JavaScript, конфигурация, схема базы данных, документация.</p>
    <p class="small">Объём программы: {VOLUME_MB} Мб. Авторов: 1. Год создания: {YEAR}.</p>
    """
    return [page(p1, "Описание, стр. 1"), page(p2, "Описание, стр. 2")]


def collect_sources(project: Path) -> list[Path]:
    files: list[Path] = []
    for root in (project / "src", project / "scripts"):
        if not root.exists():
            continue
        for path in sorted(root.rglob("*.py")):
            if "__pycache__" in path.parts or ".venv" in path.parts:
                continue
            if path.name.startswith("_"):
                continue
            files.append(path)
    return files


def listing_pages(project: Path, lines_per_page: int = 58) -> list[str]:
    files = collect_sources(project)
    rows: list[tuple[str, str]] = []
    for path in files:
        rows.append((f"### Файл: {path.relative_to(project).as_posix()}", "head"))
        try:
            content = path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            content = path.read_text(encoding="cp1251", errors="replace").splitlines()
        rows.extend((line.rstrip(), "code") for line in content)

    pages: list[str] = []
    total = max(1, (len(rows) + lines_per_page - 1) // lines_per_page)
    for index in range(total):
        chunk = rows[index * lines_per_page:(index + 1) * lines_per_page]
        parts = []
        for text, kind in chunk:
            if kind == "head":
                parts.append(f'<div class="head">{html.escape(text)}</div>')
            else:
                parts.append(f"<div>{html.escape(text) if text else '&nbsp;'}</div>")
        pages.append(page('<div class="listing">' + "".join(parts) + "</div>",
                          f"Листинг, стр. {index + 1} из {total}"))
    return pages


def find_edge() -> str | None:
    for candidate in (
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
    ):
        if Path(candidate).exists():
            return candidate
    return None


def render_pdf(edge: str, html_path: Path, pdf_path: Path) -> bool:
    subprocess.run(
        [edge, "--headless=new", "--disable-gpu", "--no-pdf-header-footer",
         f"--print-to-pdf={pdf_path}", "file:///" + html_path.as_posix()],
        capture_output=True, timeout=180,
    )
    return pdf_path.exists()


INSTRUCTION = """# Пакет для подачи на регистрацию программы для ЭВМ

## Состав

| Файл | Назначение |
|------|-----------|
| `01-Титульный-лист.pdf` | титульный лист листинга: наименование, правообладатель, авторы, язык, ОС, объём |
| `02-Реферат.pdf` | реферат для заявки (до 900 знаков) |
| `02-Реферат.txt` | текст для копирования в личный кабинет ФИПС |
| `03-Описание-программы.pdf` | назначение, область, функции, архитектура, требования |
| `04-Листинг-исходного-кода.pdf` | листинг с нумерацией страниц |
| `05-Сведения-для-заявления.md` | данные для формы |

## Порядок подачи

1. Войти в личный кабинет ФИПС (нужна УКЭП).
2. «Заявки» → «Подать заявку» → «Заявление о государственной регистрации программы для ЭВМ».
3. Заполнить сведения из `05-Сведения-для-заявления.md`.
4. Приложить материалы одним PDF: титульный лист, реферат, листинг (в указанном порядке).
5. Приложить согласия на обработку персональных данных и указание сведений об авторе.
6. Оплатить пошлину по действующему тарифу и приложить платёжный документ.
7. Подписать заявление УКЭП и отправить.

## Проверить перед отправкой

* паспортные данные и адрес — вписываются в форме кабинета;
* соавторы (если есть) — добавить в раздел «Авторы»;
* при подаче от организации — приложить документ о правах;
* актуальные требования к реферату и размер пошлины — на сайте ФИПС.
"""


def main() -> int:
    parser = argparse.ArgumentParser(description="Сборка пакета для Роспатента")
    parser.add_argument("--project", default=".")
    parser.add_argument("--out", default="Сборка")
    args = parser.parse_args()

    project = Path(args.project).resolve()
    out_dir = (project / args.out).resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    edge = find_edge()
    if edge is None:
        print("Edge не найден: будут сохранены только HTML-файлы.")

    tmp = Path(tempfile.mkdtemp(prefix="rid_"))
    jobs = [
        ("01-Титульный-лист", title_pages()),
        ("02-Реферат", referat_pages()),
        ("03-Описание-программы", description_pages()),
        ("04-Листинг-исходного-кода", listing_pages(project)),
    ]
    for name, pages in jobs:
        html_file = tmp / f"{name}.html"
        html_file.write_text(doc(name, pages), encoding="utf-8")
        if edge:
            pdf_file = tmp / f"{name}.pdf"
            if render_pdf(edge, html_file, pdf_file):
                target = out_dir / f"{name}.pdf"
                shutil.copyfile(pdf_file, target)
                print(f"PDF: {target.name} ({target.stat().st_size // 1024} КБ)")
                continue
        shutil.copyfile(html_file, out_dir / f"{name}.html")
        print(f"HTML: {name}.html")

    (out_dir / "02-Реферат.txt").write_text(REFERAT + "\n", encoding="utf-8")
    (out_dir / "00-Инструкция.md").write_text(INSTRUCTION, encoding="utf-8")

    sources = collect_sources(project)
    total_lines = sum(len(p.read_text(encoding="utf-8", errors="replace").splitlines()) for p in sources)
    (out_dir / "05-Сведения-для-заявления.md").write_text(
        f"""# Сведения для заявления

| Поле | Значение |
|------|----------|
| Наименование программы | {PROGRAM_NAME} |
| Версия | {VERSION} |
| Правообладатель | {OWNER} |
| Автор | {AUTHOR} |
| Язык программирования | {LANGUAGE} |
| Операционная система | {OS} |
| Объём программы | {VOLUME_MB} Мб |
| Год создания | {YEAR} |
| Файлов исходного кода | {len(sources)} |
| Строк исходного кода | {total_lines} |
""",
        encoding="utf-8",
    )

    shutil.rmtree(tmp, ignore_errors=True)
    print(f"Готово: {out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
