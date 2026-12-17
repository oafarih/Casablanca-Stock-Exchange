from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = '0001'
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table('assets',
    sa.Column('symbol', sa.String(), nullable=False),
    sa.Column('asset', sa.String(), nullable=False),
    sa.Column('type', sa.String(), nullable=False),
    sa.Column('exchange', sa.String(), nullable=True),
    sa.Column('sector', sa.String(), nullable=True),
    sa.Column('sector_abbreviation', sa.String(), nullable=True),
    sa.PrimaryKeyConstraint('symbol')
    )
    op.create_table('bulletin_index',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('date', sa.Date(), nullable=False),
    sa.Column('asset', sa.String(), nullable=False),
    sa.Column('close', sa.Double(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_bulletin_index_asset_date', 'bulletin_index', ['asset', 'date'], unique=False)
    op.create_index(op.f('ix_bulletin_index_date'), 'bulletin_index', ['date'], unique=False)
    op.create_table('bulletin_prices',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('date', sa.Date(), nullable=False),
    sa.Column('isin', sa.String(), nullable=True),
    sa.Column('asset', sa.String(), nullable=False),
    sa.Column('number_of_shares', sa.BigInteger(), nullable=True),
    sa.Column('sector_abbreviation', sa.String(), nullable=True),
    sa.Column('par_value', sa.BigInteger(), nullable=True),
    sa.Column('open', sa.Double(), nullable=True),
    sa.Column('close', sa.Double(), nullable=True),
    sa.Column('high', sa.Double(), nullable=True),
    sa.Column('low', sa.Double(), nullable=True),
    sa.Column('best_bid', sa.Double(), nullable=True),
    sa.Column('best_offer', sa.Double(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_bulletin_prices_asset_date', 'bulletin_prices', ['asset', 'date'], unique=False)
    op.create_index(op.f('ix_bulletin_prices_date'), 'bulletin_prices', ['date'], unique=False)
    op.create_table('bulletin_transactions',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('date', sa.Date(), nullable=False),
    sa.Column('asset', sa.String(), nullable=False),
    sa.Column('price', sa.Double(), nullable=True),
    sa.Column('quantity', sa.Double(), nullable=True),
    sa.Column('quantity_mad', sa.Double(), nullable=True),
    sa.Column('number_of_contracts', sa.Double(), nullable=True),
    sa.Column('market', sa.String(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_bulletin_transactions_asset_date', 'bulletin_transactions', ['asset', 'date'], unique=False)
    op.create_index(op.f('ix_bulletin_transactions_date'), 'bulletin_transactions', ['date'], unique=False)
    op.create_table('holidays',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('date', sa.Date(), nullable=False),
    sa.Column('label', sa.String(), nullable=True),
    sa.Column('nature', sa.String(), nullable=True),
    sa.Column('is_confirmed', sa.Boolean(), nullable=True),
    sa.Column('scraped_at', sa.DateTime(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index(op.f('ix_holidays_date'), 'holidays', ['date'], unique=False)
    op.create_table('ingested_articles',
    sa.Column('source_key', sa.String(), nullable=False),
    sa.Column('ingested_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('source_key')
    )
    op.create_table('ingested_reports',
    sa.Column('source_key', sa.String(), nullable=False),
    sa.Column('report_date', sa.Date(), nullable=True),
    sa.Column('ingested_at', sa.DateTime(), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('source_key')
    )
    op.create_table('market_daily',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('date', sa.Date(), nullable=False),
    sa.Column('asset', sa.String(), nullable=False),
    sa.Column('symbol', sa.String(), nullable=True),
    sa.Column('sector', sa.String(), nullable=True),
    sa.Column('sector_abbreviation', sa.String(), nullable=True),
    sa.Column('open', sa.Double(), nullable=True),
    sa.Column('high', sa.Double(), nullable=True),
    sa.Column('low', sa.Double(), nullable=True),
    sa.Column('close', sa.Double(), nullable=True),
    sa.Column('volume', sa.Double(), nullable=True),
    sa.Column('best_bid', sa.Double(), nullable=True),
    sa.Column('best_offer', sa.Double(), nullable=True),
    sa.Column('mad', sa.BigInteger(), nullable=True),
    sa.Column('transactions', sa.BigInteger(), nullable=True),
    sa.Column('price_discoveries', sa.BigInteger(), nullable=True),
    sa.Column('market_capitalization', sa.Double(), nullable=True),
    sa.Column('turnover_ratio', sa.Double(), nullable=True),
    sa.Column('market_cap_dominance', sa.Double(), nullable=True),
    sa.Column('volume_dominance', sa.Double(), nullable=True),
    sa.Column('bid_offer_spread', sa.Double(), nullable=True),
    sa.Column('close_offer_spread', sa.Double(), nullable=True),
    sa.Column('close_bid_spread', sa.Double(), nullable=True),
    sa.Column('pct_change', sa.Double(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_market_daily_asset_date', 'market_daily', ['asset', 'date'], unique=False)
    op.create_index(op.f('ix_market_daily_date'), 'market_daily', ['date'], unique=False)
    op.create_table('market_orders',
    sa.Column('id', sa.BigInteger(), nullable=False),
    sa.Column('date', sa.Date(), nullable=False),
    sa.Column('asset', sa.String(), nullable=False),
    sa.Column('price', sa.Double(), nullable=True),
    sa.Column('quantity', sa.Double(), nullable=True),
    sa.Column('quantity_mad', sa.Double(), nullable=True),
    sa.Column('number_of_contracts', sa.Double(), nullable=True),
    sa.Column('market', sa.String(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_market_orders_asset_date', 'market_orders', ['asset', 'date'], unique=False)
    op.create_index(op.f('ix_market_orders_date'), 'market_orders', ['date'], unique=False)
    op.create_table('news_articles',
    sa.Column('url', sa.String(), nullable=False),
    sa.Column('category', sa.String(), nullable=True),
    sa.Column('title', sa.String(), nullable=True),
    sa.Column('date', sa.String(), nullable=True),
    sa.Column('lead', sa.String(), nullable=True),
    sa.Column('body', sa.String(), nullable=True),
    sa.Column('image_url', sa.String(), nullable=True),
    sa.Column('tags', sa.ARRAY(sa.String()), nullable=True),
    sa.Column('title_listing', sa.String(), nullable=True),
    sa.Column('date_listing', sa.String(), nullable=True),
    sa.Column('author_listing', sa.String(), nullable=True),
    sa.Column('excerpt_listing', sa.String(), nullable=True),
    sa.Column('error', sa.String(), nullable=True),
    sa.PrimaryKeyConstraint('url')
    )


def downgrade() -> None:
    op.drop_table('news_articles')
    op.drop_index(op.f('ix_market_orders_date'), table_name='market_orders')
    op.drop_index('ix_market_orders_asset_date', table_name='market_orders')
    op.drop_table('market_orders')
    op.drop_index(op.f('ix_market_daily_date'), table_name='market_daily')
    op.drop_index('ix_market_daily_asset_date', table_name='market_daily')
    op.drop_table('market_daily')
    op.drop_table('ingested_reports')
    op.drop_table('ingested_articles')
    op.drop_index(op.f('ix_holidays_date'), table_name='holidays')
    op.drop_table('holidays')
    op.drop_index(op.f('ix_bulletin_transactions_date'), table_name='bulletin_transactions')
    op.drop_index('ix_bulletin_transactions_asset_date', table_name='bulletin_transactions')
    op.drop_table('bulletin_transactions')
    op.drop_index(op.f('ix_bulletin_prices_date'), table_name='bulletin_prices')
    op.drop_index('ix_bulletin_prices_asset_date', table_name='bulletin_prices')
    op.drop_table('bulletin_prices')
    op.drop_index(op.f('ix_bulletin_index_date'), table_name='bulletin_index')
    op.drop_index('ix_bulletin_index_asset_date', table_name='bulletin_index')
    op.drop_table('bulletin_index')
    op.drop_table('assets')
