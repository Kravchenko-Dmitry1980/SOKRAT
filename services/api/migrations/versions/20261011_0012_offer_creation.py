"""Allow idempotent creation of organization-scoped access offers."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20261011_0012_offer_creation"
down_revision: str | None = "20261010_0011_publication"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_access_admin_requests_operation",
        "access_admin_requests",
        type_="check",
    )
    op.create_check_constraint(
        "ck_access_admin_requests_operation",
        "access_admin_requests",
        "operation IN ('entitlement_grant', 'activation_code', 'offer_create')",
    )


def downgrade() -> None:
    has_offer_requests = (
        op.get_bind()
        .execute(
            sa.text(
                "SELECT EXISTS ("
                "SELECT 1 FROM access_admin_requests WHERE operation = 'offer_create'"
                ")"
            )
        )
        .scalar_one()
    )
    if has_offer_requests:
        raise RuntimeError("Cannot downgrade while idempotent offer creation records exist.")
    op.drop_constraint(
        "ck_access_admin_requests_operation",
        "access_admin_requests",
        type_="check",
    )
    op.create_check_constraint(
        "ck_access_admin_requests_operation",
        "access_admin_requests",
        "operation IN ('entitlement_grant', 'activation_code')",
    )
