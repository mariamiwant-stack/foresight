-- Схема PostgreSQL 15 для PredictBot.
-- Таблицы измерений, признаков, прогнозов и событий секционированы по месяцам.
-- Скрипт идемпотентен: повторный запуск не ломает существующую базу.

CREATE TABLE IF NOT EXISTS equipment (
    id            serial PRIMARY KEY,
    code          varchar(64)  NOT NULL UNIQUE,
    name          varchar(128) NOT NULL DEFAULT '',
    robot_model   varchar(128) NOT NULL DEFAULT '',
    workshop      varchar(128) NOT NULL DEFAULT '',
    commissioned  timestamptz
);

CREATE TABLE IF NOT EXISTS sensor (
    id           serial PRIMARY KEY,
    equipment_id integer NOT NULL REFERENCES equipment(id) ON DELETE CASCADE,
    kind         varchar(32) NOT NULL,
    axis         varchar(8)  NOT NULL DEFAULT '',
    serial       varchar(64) NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS ix_sensor_equipment ON sensor (equipment_id);

CREATE TABLE IF NOT EXISTS tag (
    id         serial PRIMARY KEY,
    sensor_id  integer NOT NULL REFERENCES sensor(id) ON DELETE CASCADE,
    code       varchar(128) NOT NULL UNIQUE,
    unit       varchar(16)  NOT NULL DEFAULT '',
    scale      double precision NOT NULL DEFAULT 1.0,
    "offset"   double precision NOT NULL DEFAULT 0.0,
    deadband   double precision NOT NULL DEFAULT 0.0,
    poll_ms    integer NOT NULL DEFAULT 100
);
CREATE INDEX IF NOT EXISTS ix_tag_sensor ON tag (sensor_id);

CREATE TABLE IF NOT EXISTS measurement (
    id      bigserial,
    tag_id  integer NOT NULL REFERENCES tag(id) ON DELETE CASCADE,
    ts      timestamptz NOT NULL,
    value   double precision NOT NULL,
    quality smallint NOT NULL DEFAULT 2,
    CONSTRAINT measurement_pkey PRIMARY KEY (id, ts)
) PARTITION BY RANGE (ts);

CREATE TABLE IF NOT EXISTS measurement_default PARTITION OF measurement DEFAULT;
CREATE INDEX IF NOT EXISTS measurement_ts_brin ON measurement USING brin (ts) WITH (pages_per_range = 32);
CREATE UNIQUE INDEX IF NOT EXISTS measurement_tag_ts_uq ON measurement (tag_id, ts);

-- Партиции на 36 месяцев вперёд создаются заданием maintenance.py
-- либо вручную по образцу:
-- CREATE TABLE measurement_2026_01 PARTITION OF measurement
--     FOR VALUES FROM ('2026-01-01') TO ('2026-02-01');

CREATE TABLE IF NOT EXISTS feature_vector (
    id             bigserial,
    equipment_id   integer NOT NULL REFERENCES equipment(id) ON DELETE CASCADE,
    ts             timestamptz NOT NULL,
    features       jsonb NOT NULL,
    quality        smallint NOT NULL DEFAULT 2,
    missing_ratio  double precision NOT NULL DEFAULT 0.0,
    CONSTRAINT feature_vector_pkey PRIMARY KEY (id, ts)
) PARTITION BY RANGE (ts);
CREATE TABLE IF NOT EXISTS feature_vector_default PARTITION OF feature_vector DEFAULT;
CREATE INDEX IF NOT EXISTS feature_vector_keys ON feature_vector USING gin (features jsonb_path_ops);

CREATE TABLE IF NOT EXISTS prediction (
    id            bigserial,
    equipment_id  integer NOT NULL REFERENCES equipment(id) ON DELETE CASCADE,
    ts            timestamptz NOT NULL,
    state         smallint NOT NULL,
    probability   double precision NOT NULL,
    rul_hours     double precision,
    model_version varchar(32) NOT NULL DEFAULT 'dev',
    CONSTRAINT prediction_pkey PRIMARY KEY (id, ts)
) PARTITION BY RANGE (ts);
CREATE TABLE IF NOT EXISTS prediction_default PARTITION OF prediction DEFAULT;
CREATE INDEX IF NOT EXISTS prediction_eq_ts ON prediction (equipment_id, ts DESC);

CREATE TABLE IF NOT EXISTS event (
    id           bigserial PRIMARY KEY,
    equipment_id integer NOT NULL REFERENCES equipment(id) ON DELETE CASCADE,
    ts           timestamptz NOT NULL DEFAULT now(),
    kind         varchar(32) NOT NULL,
    severity     varchar(16) NOT NULL,
    message      text NOT NULL,
    payload      jsonb NOT NULL DEFAULT '{}'::jsonb
);
CREATE INDEX IF NOT EXISTS ix_event_ts ON event (ts DESC);
CREATE INDEX IF NOT EXISTS ix_event_equipment ON event (equipment_id, ts DESC);

CREATE TABLE IF NOT EXISTS ml_model (
    id         serial PRIMARY KEY,
    version    varchar(32) NOT NULL UNIQUE,
    trained_at timestamptz NOT NULL DEFAULT now(),
    metrics    jsonb NOT NULL DEFAULT '{}'::jsonb,
    path       varchar(255) NOT NULL DEFAULT '',
    active     boolean NOT NULL DEFAULT true
);

CREATE TABLE IF NOT EXISTS role (
    id   serial PRIMARY KEY,
    code varchar(32) NOT NULL UNIQUE,
    name varchar(64) NOT NULL
);

CREATE TABLE IF NOT EXISTS app_user (
    id            serial PRIMARY KEY,
    username      varchar(64) NOT NULL UNIQUE,
    password_hash varchar(128) NOT NULL DEFAULT '',
    active        boolean NOT NULL DEFAULT true,
    role_id       integer REFERENCES role(id)
);

CREATE TABLE IF NOT EXISTS user_role (
    id      serial PRIMARY KEY,
    user_id integer NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
    role_id integer NOT NULL REFERENCES role(id) ON DELETE CASCADE,
    CONSTRAINT uq_user_role UNIQUE (user_id, role_id)
);

CREATE TABLE IF NOT EXISTS threshold (
    id           serial PRIMARY KEY,
    equipment_id integer REFERENCES equipment(id),
    metric       varchar(64) NOT NULL,
    warning      double precision NOT NULL DEFAULT 0.65,
    prefailure    double precision NOT NULL DEFAULT 0.85
);

CREATE TABLE IF NOT EXISTS audit_log (
    id      bigserial PRIMARY KEY,
    user_id integer REFERENCES app_user(id),
    ts      timestamptz NOT NULL DEFAULT now(),
    action  varchar(64) NOT NULL,
    payload jsonb NOT NULL DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS setting (
    key   varchar(64) PRIMARY KEY,
    value text NOT NULL DEFAULT ''
);

-- Часовые агрегаты для графиков и отчётов.
CREATE MATERIALIZED VIEW IF NOT EXISTS mv_feature_hourly AS
SELECT equipment_id,
       date_trunc('hour', ts) AS bucket,
       count(*)               AS samples,
       avg((features->>'rms_z')::double precision)      AS rms_z_avg,
       max((features->>'kurtosis_z')::double precision) AS kurtosis_z_max
FROM feature_vector
GROUP BY equipment_id, date_trunc('hour', ts);
CREATE UNIQUE INDEX IF NOT EXISTS mv_feature_hourly_uq ON mv_feature_hourly (equipment_id, bucket);
