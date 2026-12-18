from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0002'
down_revision: str | None = '0001'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('corporate_actions',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('date', sa.Date(), nullable=False),
    sa.Column('asset', sa.String(), nullable=False),
    sa.Column('symbol', sa.String(), nullable=True),
    sa.Column('current_asset', sa.String(), nullable=False),
    sa.Column('current_symbol', sa.String(), nullable=True),
    sa.Column('event_type', sa.String(), nullable=False),
    sa.Column('related_date', sa.Date(), nullable=True),
    sa.Column('previous_date', sa.Date(), nullable=True),
    sa.Column('par_value_before', sa.Double(), nullable=True),
    sa.Column('par_value_after', sa.Double(), nullable=True),
    sa.Column('shares_before', sa.Double(), nullable=True),
    sa.Column('shares_after', sa.Double(), nullable=True),
    sa.Column('close_before', sa.Double(), nullable=True),
    sa.Column('close_after', sa.Double(), nullable=True),
    sa.Column('share_ratio', sa.Double(), nullable=True),
    sa.Column('price_factor', sa.Double(), nullable=True),
    sa.Column('reverted', sa.Boolean(), nullable=True),
    sa.Column('description', sa.String(), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_corporate_actions_asset_date', 'corporate_actions', ['asset', 'date'], unique=False)
    op.create_index(op.f('ix_corporate_actions_date'), 'corporate_actions', ['date'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_corporate_actions_date'), table_name='corporate_actions')
    op.drop_index('ix_corporate_actions_asset_date', table_name='corporate_actions')
    op.drop_table('corporate_actions')
