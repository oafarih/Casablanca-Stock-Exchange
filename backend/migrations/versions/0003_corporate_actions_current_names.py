from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0003'
down_revision: str | None = '0002'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute('DELETE FROM corporate_actions')
    op.add_column('corporate_actions', sa.Column('current_asset', sa.String(), nullable=False))
    op.add_column('corporate_actions', sa.Column('current_symbol', sa.String(), nullable=True))


def downgrade() -> None:
    op.drop_column('corporate_actions', 'current_symbol')
    op.drop_column('corporate_actions', 'current_asset')
