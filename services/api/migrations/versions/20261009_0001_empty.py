"""Empty schema baseline; domain tables arrive with T02 and later migrations."""

from collections.abc import Sequence

revision: str = "20261009_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    pass


def downgrade() -> None:
    pass
