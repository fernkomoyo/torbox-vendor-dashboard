"""Add managed Stremio credentials vault, addon sync metadata, and message_settings table.

Revision ID: 0004_managed_stremio_and_messaging
Revises: 0003_billing_and_payments
Create Date: 2026-12-20 23:55:00
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_managed_stremio_and_messaging"
down_revision: Union[str, None] = "0003_billing_and_payments"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    customer_cols = {col["name"] for col in inspector.get_columns("customers")}

    if "encrypted_stremio_password" not in customer_cols:
        op.add_column("customers", sa.Column("encrypted_stremio_password", sa.Text(), nullable=True))
    if "stremio_addons_synced_at" not in customer_cols:
        op.add_column(
            "customers",
            sa.Column("stremio_addons_synced_at", sa.DateTime(timezone=True), nullable=True),
        )
    if "stremio_synced_addons" not in customer_cols:
        op.add_column("customers", sa.Column("stremio_synced_addons", sa.JSON(), nullable=True))

    if "message_settings" not in existing_tables:
        op.create_table(
            "message_settings",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column(
                "service_name",
                sa.String(length=128),
                nullable=False,
                server_default="Stremio",
            ),
            sa.Column("zelle_handle", sa.String(length=255), nullable=True),
            sa.Column("venmo_handle", sa.String(length=255), nullable=True),
            sa.Column("cashapp_handle", sa.String(length=255), nullable=True),
            sa.Column("paypal_handle", sa.String(length=255), nullable=True),
            sa.Column("apple_pay_handle", sa.String(length=255), nullable=True),
            sa.Column("welcome_template", sa.Text(), nullable=False),
            sa.Column("renewal_template", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade() -> None:
    op.drop_table("message_settings")
    op.drop_column("customers", "stremio_synced_addons")
    op.drop_column("customers", "stremio_addons_synced_at")
    op.drop_column("customers", "encrypted_stremio_password")
