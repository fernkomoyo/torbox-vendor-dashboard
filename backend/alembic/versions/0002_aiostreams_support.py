"""Add AIOStreams v2 JSON config templates and per-customer AIOStreams profiles.

Revision ID: 0002_aiostreams_support
Revises: 0001_initial_schema
Create Date: 2026-12-20 22:45:00
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_aiostreams_support"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "addon_templates",
        sa.Column(
            "template_type",
            sa.String(length=32),
            nullable=False,
            server_default="url_template",
        ),
    )
    op.add_column("addon_templates", sa.Column("config_json", sa.JSON(), nullable=True))

    op.add_column("customers", sa.Column("aiostreams_uuid", sa.String(length=128), nullable=True))
    op.add_column(
        "customers", sa.Column("aiostreams_instance_url", sa.String(length=512), nullable=True)
    )
    op.add_column("customers", sa.Column("encrypted_aiostreams_password", sa.Text(), nullable=True))
    op.add_column("customers", sa.Column("aiostreams_manifest_url", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("customers", "aiostreams_manifest_url")
    op.drop_column("customers", "encrypted_aiostreams_password")
    op.drop_column("customers", "aiostreams_instance_url")
    op.drop_column("customers", "aiostreams_uuid")
    op.drop_column("addon_templates", "config_json")
    op.drop_column("addon_templates", "template_type")
