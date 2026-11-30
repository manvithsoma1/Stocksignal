"""add subscription costing, start date, cost update notice, and billing qr

Revision ID: 0014_subscription_costing_dates
Revises: 0013_store_payment_qr
Create Date: 2026-11-30
"""
from alembic import op
import sqlalchemy as sa

revision = "0014_subscription_costing_dates"
down_revision = "0013_store_payment_qr"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "saas_subscriptions" in inspector.get_table_names():
        cols = {c["name"] for c in inspector.get_columns("saas_subscriptions")}
        if "monthly_cost_inr" not in cols:
            op.add_column(
                "saas_subscriptions",
                sa.Column("monthly_cost_inr", sa.Numeric(12, 2), nullable=False, server_default="7999.00"),
            )
        if "started_at" not in cols:
            op.add_column("saas_subscriptions", sa.Column("started_at", sa.DateTime(timezone=True), nullable=True))
        if "cost_updated_at" not in cols:
            op.add_column("saas_subscriptions", sa.Column("cost_updated_at", sa.DateTime(timezone=True), nullable=True))
        if "cost_update_note" not in cols:
            op.add_column("saas_subscriptions", sa.Column("cost_update_note", sa.Text, nullable=True))
        if "billing_qr_data_url" not in cols:
            op.add_column("saas_subscriptions", sa.Column("billing_qr_data_url", sa.Text, nullable=True))


def downgrade() -> None:
    pass
