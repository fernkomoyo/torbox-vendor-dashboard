"""Initial TorBox vendor dashboard schema.

Revision ID: 0001_initial_schema
Revises: None
Create Date: 2026-12-20 00:00:00
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "vendor_snapshot",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("vendor_id", sa.String(length=128), nullable=True),
        sa.Column("vendor_email", sa.String(length=255), nullable=True),
        sa.Column("vendor_status", sa.String(length=64), nullable=False, server_default="unknown"),
        sa.Column("plan_name", sa.String(length=128), nullable=False, server_default="Unknown"),
        sa.Column("users_allowed", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("current_users", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("can_register_new", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("can_generate_vouchers", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("paid_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("raw_metadata", sa.JSON(), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "customers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("torbox_auth_id", sa.String(length=255), nullable=True),
        sa.Column("encrypted_torbox_api_token", sa.Text(), nullable=True),
        sa.Column("stremio_email", sa.String(length=255), nullable=True),
        sa.Column("stremio_notes", sa.Text(), nullable=True),
        sa.Column("plan_name", sa.String(length=128), nullable=False, server_default="Vendor Pool"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="active"),
        sa.Column("premium_expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("payment_status", sa.String(length=32), nullable=False, server_default="pending"),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("email"),
        sa.UniqueConstraint("torbox_auth_id"),
    )
    op.create_index("ix_customers_email", "customers", ["email"], unique=True)
    op.create_index("ix_customers_torbox_auth_id", "customers", ["torbox_auth_id"], unique=True)
    op.create_index("ix_customers_status", "customers", ["status"], unique=False)
    op.create_index("ix_customers_payment_status", "customers", ["payment_status"], unique=False)
    op.create_index("ix_customers_premium_expires_at", "customers", ["premium_expires_at"], unique=False)

    op.create_table(
        "addon_templates",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("url_template", sa.Text(), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=64), nullable=False),
        sa.Column("actor", sa.String(length=255), nullable=False),
        sa.Column("target_customer_id", sa.Uuid(), nullable=True),
        sa.Column("target_email", sa.String(length=255), nullable=True),
        sa.Column("details", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["target_customer_id"], ["customers.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_logs_action", "audit_logs", ["action"], unique=False)
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_audit_logs_created_at", table_name="audit_logs")
    op.drop_index("ix_audit_logs_action", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_table("addon_templates")
    op.drop_index("ix_customers_premium_expires_at", table_name="customers")
    op.drop_index("ix_customers_payment_status", table_name="customers")
    op.drop_index("ix_customers_status", table_name="customers")
    op.drop_index("ix_customers_torbox_auth_id", table_name="customers")
    op.drop_index("ix_customers_email", table_name="customers")
    op.drop_table("customers")
    op.drop_table("vendor_snapshot")
