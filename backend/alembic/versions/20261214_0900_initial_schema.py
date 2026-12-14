"""initial schema

Every table StreamLens keeps, built from the models in `app/db/models.py`, so a new
deployment starts from one revision. Tables are created only when absent, because startup's
`create_all` may have made them first. `alembic upgrade --sql` writes the full DDL.

Revision ID: 0001_initial
Revises:
Create Date: 2026-12-14 09:00:00.000000
"""

from __future__ import annotations

from alembic import context, op
from sqlalchemy.schema import CreateIndex, CreateTable

from app.db.models import Base

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    if context.is_offline_mode():
        for table in Base.metadata.sorted_tables:
            op.execute(CreateTable(table))
            for index in sorted(table.indexes, key=lambda i: i.name or ""):
                op.execute(CreateIndex(index))
        return
    Base.metadata.create_all(bind=op.get_bind(), checkfirst=True)


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
