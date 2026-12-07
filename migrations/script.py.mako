"""Шаблон миграции Alembic."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "REVISION"
down_revision = "DOWN_REVISION"
branch_labels = None
depends_on = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
