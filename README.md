# Foresight

**Predictive maintenance for industrial robots.**

`1.0.0` · Python 3.10+ · FastAPI · MIT

Интеллектуальная система предиктивного обслуживания промышленных роботов:
приём телеметрии, расчёт диагностических признаков, классификация состояния
узла, оценка остаточного ресурса, журнал событий, веб-интерфейс и отчётность.

Проект реализует программную часть научно-исследовательской работы
«Разработка интеллектуальной системы предиктивного обслуживания промышленных
роботов» (программа «УМНИК», этапы 1–2) и доводит лабораторные алгоритмы
до готового к внедрению комплекса.

## Что внутри

| Слой | Модуль | Назначение |
|------|--------|-----------|
| Сбор | `integrations/` | OPC UA (подписки), MQTT, Modbus TCP, импорт CSV |
| Приём | `services/ingestion.py` | нормализация, качество, защита от дублей |
| Признаки | `features/` | 19 признаков в скользящем окне 1 с с шагом 0,5 с |
| Прогноз | `ml/` | случайный лес (120 деревьев), градиентный бустинг для RUL |
| События | `services/events.py` | пороги 0,65 / 0,85 и подавление дребезга по 3 окнам |
| Хранение | `db/` | PostgreSQL (партиционирование) или SQLite для демо |
| API | `api/` | FastAPI, REST + WebSocket, OpenAPI 3.1 |
| Интерфейс | `web/` | дашборд без сборки: HTML + ванильный JS + SVG-график |
| Симулятор | `simulator/` | генерация телеметрии 100 Гц со сценарием деградации |

Реализация машинного обучения не требует numpy и scikit-learn: деревья,
ансамбль и бустинг написаны на чистом Python, поэтому модель обучается и
применяется на том же одноплатном контроллере, где работает сбор данных.

## Быстрый старт

```bash
python -m venv .venv
source .venv/bin/activate         # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt

python scripts/init_db.py         # схема + роли
python scripts/seed_demo.py       # два робота, теги, пороги
python scripts/train_model.py     # обучение и версия модели
python scripts/run_simulator.py --seconds 90   # прогон сценария деградации
python -m uvicorn predictbot.api.app:app --port 8000
```

Дашборд: <http://localhost:8000>, документация API: <http://localhost:8000/api/docs>.

## CLI

```bash
python -m predictbot.cli init-db
python -m predictbot.cli train --per-state 220 --trees 60
python -m predictbot.cli simulate --seconds 60
python -m predictbot.cli report --hours 24
python -m predictbot.cli serve --port 8000
```

## Тесты

```bash
python -m pytest -q      # 40 тестов, около 20 с
```

Покрыты расчёт признаков, деревья и ансамбль, обучение и метрики, конвейер
и события, слой хранения, REST API и импорт CSV.

## Структура

```
config/        конфигурация и сопоставление тегов OPC UA
db/            DDL для PostgreSQL
migrations/    Alembic
src/predictbot/
  api/         FastAPI, маршруты, безопасность
  db/          ORM-модели, репозиторий
  features/    окна и признаки
  integrations/ OPC UA, MQTT, Modbus, CSV
  ml/          деревья, лес, RUL, датасет, реестр
  services/    приём, конвейер, события, отчёты
  simulator/   симулятор робота
  web/         дашборд
scripts/       инициализация, демо-данные, обучение, симулятор
tests/         pytest
docs/          проектная документация (9 документов)
```

## Документация

1. [Архитектура](docs/01-architecture.md)
2. [База данных](docs/02-database.md)
3. [REST API](docs/03-api.md)
4. [Машинное обучение](docs/04-ml.md)
5. [Развёртывание](docs/05-deployment.md)
6. [Руководство пользователя](docs/06-user-guide.md)
7. [Тестирование](docs/07-testing.md)
8. [План развития](docs/08-roadmap.md)
9. [Соответствие требованиям ТЗ](docs/09-compliance.md)

## Лицензия и статус

Проект подготовлен как результат НИР. Сторонние библиотеки — FastAPI,
SQLAlchemy, Pydantic, PyYAML; опционально asyncua, paho-mqtt, pymodbus,
psycopg. Машинное обучение и обработка сигналов — собственная реализация.

## Безопасность

Foresight не содержит ключей и паролей. Конфигурация задаётся через
переменные окружения и `.env`; файл `.env` исключён из git. Демо-база и
обученная модель также исключены. Подробнее — в [SECURITY.md](SECURITY.md).

## Лицензия

MIT. См. [LICENSE](LICENSE).
