# База данных

## 1. Общая схема

14 таблиц, четыре группы:

| Группа | Таблицы |
|--------|---------|
| Справочники | `equipment`, `sensor`, `tag`, `ml_model` |
| Измерения | `measurement`, `feature_vector` |
| Аналитика | `prediction`, `event` |
| Служебные | `app_user`, `role`, `user_role`, `threshold`, `audit_log`, `setting` |

Полный DDL для PostgreSQL: [`db/postgres_schema.sql`](../db/postgres_schema.sql).
Для демо и тестов используется SQLite — схема создаётся из ORM-моделей
(`Base.metadata.create_all`).

## 2. Ключевые таблицы

### measurement

```sql
CREATE TABLE measurement (
    id      bigserial,
    tag_id  integer NOT NULL REFERENCES tag(id),
    ts      timestamptz NOT NULL,
    value   double precision NOT NULL,
    quality smallint NOT NULL DEFAULT 2,
    PRIMARY KEY (id, ts)
) PARTITION BY RANGE (ts);
```

* партиционирование по месяцу (36 партиций + `measurement_default`);
* BRIN-индекс по `ts` (монотонно растущие метки);
* уникальный индекс `(tag_id, ts)` — защита от дублей при повторной отправке;
* `quality`: 2 — достоверно, 1 — сомнительно, 0 — недостоверно.

### feature_vector

Хранит вектор из 19 признаков в `jsonb`. GIN-индекс `jsonb_path_ops`
позволяет выбирать по отдельным ключам без изменения схемы.

### prediction

`state` (0/1), `probability`, `rul_hours`, `model_version` — история прогнозов,
по ней строятся тренды и отчёт о достижении показателей.

### event

`kind` (`state_change`, `threshold`, `channel_degraded`, `model_updated`),
`severity` (`info`, `warning`, `prefailure`, `critical`), текстовое сообщение
и `payload` с числовыми подробностями.

## 3. Объём и срок хранения

| Таблица | Строк за 36 мес. | Объём |
|---------|-----------------|-------|
| measurement | 9,46 млн | ~0,9 ГБ с индексами |
| feature_vector | 3,15 млн | ~1,1 ГБ |
| prediction | 1,05 млн | ~0,15 ГБ |
| event | ~0,3 млн | ~0,05 ГБ |
| **Итого** | ~14 млн | **~2,4 ГБ** |

Расчёт: 8 640 записей/сут (период усреднения 10 с) × 1 095 сут.
Удаление устаревших данных — отсечение партиции (`DROP TABLE ... PARTITION`),
без массового `DELETE`.

## 4. Индексирование

| Индекс | Назначение |
|--------|-----------|
| `measurement_ts_brin` | диапазонные выборки по времени |
| `measurement_tag_ts` | ряд одного тега за интервал |
| `prediction_eq_ts` | последний прогноз по оборудованию |
| `ix_event_ts`, `ix_event_equipment` | журнал событий |
| `feature_vector_keys` (GIN) | поиск по значениям признаков |

## 5. Агрегаты

`mv_feature_hourly` — часовые средние RMS и максимум эксцесса. Обновление:
`REFRESH MATERIALIZED VIEW CONCURRENTLY`. В SQLite аналог не создаётся:
дашборд запрашивает последние 120 векторов напрямую.

## 6. Миграции

* Alembic: `alembic upgrade head` (файл `migrations/versions/0001_initial.py`).
* Начальная миграция создаёт схему из метаданных и заполняет роли.
* Для PostgreSQL дополнительно применяется `db/postgres_schema.sql`
  (партиции и материализованные представления, которых нет в ORM).

## 7. Резервное копирование

* ежесуточный `pg_dump` + непрерывный архив WAL;
* глубина хранения копий — 30 суток, вынос на отдельный носитель;
* ежемесячная проверка восстановлением в отдельный экземпляр;
* контрольные суммы страниц включены.
