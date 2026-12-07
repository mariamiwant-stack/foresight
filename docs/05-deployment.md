# Развёртывание

## 1. Требования

* Python 3.10+ (проверено на 3.12 и 3.15);
* 2 ядра, 4 ГБ ОЗУ, 10 ГБ диска — для одного робота;
* PostgreSQL 12+ (рекомендуется 15) или SQLite для демонстрации;
* Astra Linux 1.8 / Windows 11 / любой Linux с systemd.

## 2. Локальный запуск

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
python scripts/init_db.py
python scripts/seed_demo.py
python scripts/train_model.py --per-state 220 --trees 60
python -m uvicorn predictbot.api.app:app --host 0.0.0.0 --port 8000
```

Переменные окружения (файл `.env.example`):

| Переменная | По умолчанию | Назначение |
|-----------|--------------|-----------|
| `PREDICTBOT_DB_URL` | `sqlite:///./data/predictbot.db` | строка подключения |
| `PREDICTBOT_API_KEY` | `change-me` | ключ шлюза |
| `PREDICTBOT_JWT_SECRET` | `change-me-too` | подпись маркеров |
| `PREDICTBOT_MODEL_PATH` | `models/robot_rf.json` | файл модели |
| `PREDICTBOT_LOG_LEVEL` | `INFO` | уровень логов |

## 3. Docker

```bash
docker compose up --build -d
```

Поднимаются два сервиса: `db` (PostgreSQL 15, схема применяется из
`db/postgres_schema.sql`) и `app` (FastAPI на порту 8000).

## 4. PostgreSQL

```bash
createdb predictbot
psql -d predictbot -f db/postgres_schema.sql
export PREDICTBOT_DB_URL="postgresql+psycopg://user:pass@host:5432/predictbot"
pip install "psycopg[binary]"
alembic upgrade head      # роли и базовые таблицы
```

Партиции на 36 месяцев создаются заданием:

```sql
DO $$
DECLARE m date := date_trunc('month', now());
BEGIN
  FOR i IN 0..35 LOOP
    EXECUTE format('CREATE TABLE IF NOT EXISTS measurement_%s PARTITION OF measurement
                    FOR VALUES FROM (%L) TO (%L)',
                   to_char(m + (i || ' month')::interval, 'YYYY_MM'),
                   m + (i || ' month')::interval,
                   m + ((i + 1) || ' month')::interval);
  END LOOP;
END $$;
```

## 5. Служба systemd

```ini
[Unit]
Description=PredictBot API
After=network.target postgresql.service

[Service]
WorkingDirectory=/opt/predictbot
Environment=PREDICTBOT_DB_URL=postgresql+psycopg://predictbot:pass@localhost/predictbot
ExecStart=/opt/predictbot/.venv/bin/uvicorn predictbot.api.app:app --host 0.0.0.0 --port 8000
Restart=always
User=predictbot

[Install]
WantedBy=multi-user.target
```

## 6. Шлюз на Raspberry Pi

```bash
pip install paho-mqtt
python -m predictbot.cli simulate --code robot-01 --rate 100   # проверка
```

Для реального оборудования используется `integrations/mqtt_source.py`
или `opcua_source.py` (нужен пакет `asyncua`). Параметры подключения —
в `config/tags.robot01.yaml`.

## 7. Обслуживание

| Задача | Периодичность |
|--------|--------------|
| Резервная копия БД | ежесуточно |
| Проверка восстановления | ежемесячно |
| Переобучение модели | еженедельно или по накоплении 10 000 окон |
| Ротация логов | по 10 МБ, 5 файлов |
| Контроль свободного места | еженедельно |

## 8. Мониторинг

* `GET /health` — статус, версия модели, число единиц оборудования;
* журнал приложения — `logs/predictbot.log` (при использовании logging.yaml);
* события `channel_degraded` — сигнал о проблемах связи;
* метрики производительности снимаются встроенными средствами uvicorn.

## 9. Резервный план

При недоступности сервера шлюз продолжает писать в локальный буфер (7 суток).
При отсутствии модели система работает в эвристическом режиме — прогноз
менее точный, но конвейер и события остаются доступными.
