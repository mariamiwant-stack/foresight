# REST API

Базовый префикс: `/api/v1`. Интерактивная документация — `/api/docs`,
спецификация OpenAPI 3.1 — `/api/openapi.json`.

## Аутентификация

Два способа:

* служебный ключ шлюза — заголовок `X-API-Key: <PREDICTBOT_API_KEY>`;
* пользовательский маркер — `Authorization: Bearer <JWT>`.

Маркер выдаётся методом `POST /api/v1/auth/token` (HS256, срок 15 минут):

```bash
curl -X POST http://localhost:8000/api/v1/auth/token \
  -H "Content-Type: application/json" \
  -d '{"username":"engineer","role":"technologist"}'
```

## Методы

| Метод | Путь | Назначение |
|-------|------|-----------|
| GET | `/health` | состояние сервиса и модели |
| GET | `/equipment` | перечень оборудования с прогнозом |
| GET | `/equipment/{code}` | состояние, вероятность, ресурс, признаки |
| GET | `/equipment/{code}/features?limit=120` | история признаков для тренда |
| GET | `/measurements?tag=&start=&end=&limit=` | временной ряд тега |
| POST | `/ingest` | приём пакета измерений |
| POST | `/ingest/csv?path=` | импорт CSV с сервера |
| GET | `/events?since=&equipment=&limit=` | журнал событий |
| POST | `/reports` | сформировать отчёт (html/csv) |
| GET | `/reports/plan?horizon_hours=72` | проект регламента обслуживания |
| GET | `/models` | текущая модель и метрики |
| POST | `/models/train?per_state=&n_estimators=` | обучение новой версии |
| GET | `/models/history` | история версий |
| WS | `/stream` | поток прогнозов и событий |

## Приём телеметрии

```bash
curl -X POST http://localhost:8000/api/v1/ingest \
  -H "Content-Type: application/json" -H "X-API-Key: change-me" \
  -d '{
    "equipment": "robot-01",
    "values": {"vib_x": 0.21, "vib_y": 0.19, "vib_z": 0.24,
               "current": 4.1, "temp_motor": 55.2, "temp_gear": 48.4}
  }'
```

Ответ:

```json
{"accepted": 6, "window_ready": false, "processed": null}
```

Когда накопится окно (100 отсчётов при 100 Гц), в `processed` появится
прогноз: состояние, вероятность, ресурс, 19 признаков и события.

Идемпотентность: передайте `message_id`; повторная отправка того же пакета
не создаст дублей (на уровне БД — уникальный индекс `(tag_id, ts)`).

## Коды ошибок

| Код | Причина |
|-----|---------|
| 401 | нет ключа или маркера, истёк срок, неверная подпись |
| 404 | оборудование, файл или модель не найдены |
| 422 | некорректное тело запроса (Pydantic) |
| 500 | внутренняя ошибка (см. журнал) |

## WebSocket

`ws://localhost:8000/api/v1/stream`

При подключении приходит сообщение `hello` с текущими состояниями.
Далее — `{"type":"prediction","data":{...},"events":[...]}` на каждое
обработанное окно. Рекомендуется отправлять ping не реже раза в 30 с.

## Ограничения

* частота запросов — 60 в секунду на пользователя (настраивается);
* выборка измерений — до 5 000 точек за запрос;
* журнал событий — до 1 000 записей;
* глубина истории — 36 месяцев.
