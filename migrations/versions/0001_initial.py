"""Первичная схема PredictBot: 14 таблиц, справочники и пороги по умолчанию."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Схема создаётся из метаданных моделей: это гарантирует совпадение ORM
    # и миграции. Для PostgreSQL дополнительно применяется
    # db/postgres_schema.sql (партиционирование и материализованные
    # представления, которые ORM не описывает).
    from predictbot.db.base import Base
    from predictbot.db import models  # noqa: F401

    bind = op.get_bind()
    Base.metadata.create_all(bind=bind)

    role_table = sa.table(
        "role",
        sa.column("code", sa.String),
        sa.column("name", sa.String),
    )
    op.bulk_insert(
        role_table,
        [
            {"code": "operator", "name": "Оператор"},
            {"code": "technologist", "name": "Технолог"},
            {"code": "admin", "name": "Администратор"},
        ],
    )


def downgrade() -> None:
    from predictbot.db.base import Base

    bind = op.get_bind()
    Base.metadata.drop_all(bind=bind)
