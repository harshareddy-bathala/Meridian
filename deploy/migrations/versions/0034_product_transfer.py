"""Revision 0034 - the platform holds a product's bytes once its station sends them.

Applies sql/0034_product_transfer.sql. See deploy/migrations/_sql.py.
"""

from __future__ import annotations

from _sql import apply, not_supported

revision = "0034"
down_revision = "0033"
branch_labels = None
depends_on = None


def upgrade() -> None:
    apply("0034_product_transfer")


def downgrade() -> None:
    not_supported()
