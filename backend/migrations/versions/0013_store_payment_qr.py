"""add payment_qr_data_url to stores for custom POS UPI QR

Revision ID: 0013_store_payment_qr
Revises: 0012_auth_sessions_and_rbac
Create Date: 2026-11-30
"""
from alembic import op
import sqlalchemy as sa

revision = "0013_store_payment_qr"
down_revision = "0012_auth_sessions_and_rbac"
branch_labels = None
depends_on = None


def upgrade() -> None:
    conn = op.get_bind()
    inspector = sa.inspect(conn)
    if "stores" in inspector.get_table_names():
        cols = {c["name"] for c in inspector.get_columns("stores")}
        if "payment_qr_data_url" not in cols:
            op.add_column("stores", sa.Column("payment_qr_data_url", sa.Text, nullable=True))


def downgrade() -> None:
    pass
