"""Add per-customer billing fields, payments ledger, and billing_settings table.

Revision ID: 0003_billing_and_payments
Revises: 0002_aiostreams_support
Create Date: 2026-12-20 23:40:00
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_billing_and_payments"
down_revision: Union[str, None] = "0002_aiostreams_support"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    existing_tables = set(inspector.get_table_names())
    customer_cols = {col["name"] for col in inspector.get_columns("customers")}
    customer_indexes = {idx["name"] for idx in inspector.get_indexes("customers")}

    if "billing_cycle" not in customer_cols:
        op.add_column(
            "customers",
            sa.Column(
                "billing_cycle",
                sa.String(length=32),
                nullable=False,
                server_default="monthly",
            ),
        )
    if "price_cents" not in customer_cols:
        op.add_column("customers", sa.Column("price_cents", sa.Integer(), nullable=True))
    if "payment_method" not in customer_cols:
        op.add_column("customers", sa.Column("payment_method", sa.String(length=32), nullable=True))
    if "next_payment_due_at" not in customer_cols:
        op.add_column(
            "customers",
            sa.Column("next_payment_due_at", sa.DateTime(timezone=True), nullable=True),
        )
    if "ix_customers_next_payment_due_at" not in customer_indexes:
        op.create_index(
            "ix_customers_next_payment_due_at",
            "customers",
            ["next_payment_due_at"],
        )

    if "payments" not in existing_tables:
        op.create_table(
            "payments",
            sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
            sa.Column(
                "customer_id",
                sa.Uuid(),
                sa.ForeignKey("customers.id", ondelete="CASCADE"),
                nullable=False,
            ),
            sa.Column("amount_cents", sa.Integer(), nullable=False),
            sa.Column(
                "payment_method",
                sa.String(length=32),
                nullable=False,
                server_default="zelle",
            ),
            sa.Column("paid_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("period_months", sa.Integer(), nullable=True),
            sa.Column("notes", sa.Text(), nullable=True),
            sa.Column("recorded_by", sa.String(length=255), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_payments_customer_id", "payments", ["customer_id"])
        op.create_index("ix_payments_paid_at", "payments", ["paid_at"])

    if "billing_settings" not in existing_tables:
        op.create_table(
            "billing_settings",
            sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
            sa.Column(
                "torbox_plan_tier",
                sa.String(length=32),
                nullable=False,
                server_default="essential",
            ),
            sa.Column(
                "torbox_seat_msrp_cents",
                sa.Integer(),
                nullable=False,
                server_default="300",
            ),
            sa.Column(
                "default_customer_price_cents",
                sa.Integer(),
                nullable=False,
                server_default="500",
            ),
            sa.Column("currency", sa.String(length=8), nullable=False, server_default="USD"),
            sa.Column("snapshot_lead_days", sa.Integer(), nullable=False, server_default="7"),
            sa.Column("grace_period_days", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        )


def downgrade() -> None:
    op.drop_table("billing_settings")
    op.drop_index("ix_payments_paid_at", table_name="payments")
    op.drop_index("ix_payments_customer_id", table_name="payments")
    op.drop_table("payments")
    op.drop_index("ix_customers_next_payment_due_at", table_name="customers")
    op.drop_column("customers", "next_payment_due_at")
    op.drop_column("customers", "payment_method")
    op.drop_column("customers", "price_cents")
    op.drop_column("customers", "billing_cycle")
