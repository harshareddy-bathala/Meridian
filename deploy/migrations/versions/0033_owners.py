"""Revision 0033 - station owners: keys, sessions and maintenance windows.

Applies sql/0033_owners.sql. See deploy/migrations/_sql.py.
"""

from __future__ import annotations

from _sql import apply, not_supported

revision = "0033"
down_revision = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    apply("0033_owners")


def downgrade() -> None:
    not_supported()
