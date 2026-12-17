from datetime import date

from sqlalchemy import Connection, delete, select
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.constants import REMOVED_ASSETS
from app.db.models import Asset
from app.db.session import get_engine
from app.extract import extract_reports
from app.log import logged
from app.transform import process_market

REMOVED_LISTINGS = {
    "MA0000010639": ("DIS", "SFA"),
    "MA0000010803": ("SAM", "PEG"),
    "MA0000011777": ("DLM", "IBE"),
    "MA0000010332": ("HOL", "BMC"),
    "MA0000010464": ("AXC", "SFA"),
    "MA0000012064": ("TSF", "SFA"),
    "MA0000011140": ("NEX", "IBE"),
    "MA0000012049": ("CDA", "AGR"),
    "MA0000011439": ("LYD", "ELC"),
    "MA0000011686": ("TIM", "TRP"),
}
COPIED_COLUMNS = ("type", "exchange", "sector", "sector_abbreviation")
REDO_FROM = date.min


@logged
def add_removed_assets(conn: Connection) -> list[str]:
    columns = [getattr(Asset, column) for column in COPIED_COLUMNS]
    for isin, (symbol, sector) in REMOVED_LISTINGS.items():
        name = REMOVED_ASSETS[isin]
        reference = conn.execute(
            select(*columns).where(Asset.sector_abbreviation == sector, Asset.asset != name).order_by(Asset.symbol).limit(1)
        ).first()
        if reference is None:
            raise LookupError(f"no asset in sector {sector} is in the assets table, so {name} has no sector to copy")
        owner = conn.execute(select(Asset.asset).where(Asset.symbol == symbol)).scalar_one_or_none()
        if owner not in (None, name):
            raise ValueError(f"{symbol} already belongs to {owner}, so it can't be given to {name}")
        values = dict(reference._mapping)
        conn.execute(delete(Asset).where(Asset.asset == name, Asset.symbol != symbol))
        conn.execute(
            pg_insert(Asset)
            .values(symbol=symbol, asset=name, **values)
            .on_conflict_do_update(index_elements=[Asset.symbol], set_={"asset": name, **values})
        )
    return [symbol for symbol, _ in REMOVED_LISTINGS.values()]


@logged
def main() -> int:
    engine = get_engine()
    with engine.begin() as conn:
        add_removed_assets(conn)
    extracted = extract_reports.main(REDO_FROM)
    process_market.main()
    return extracted


if __name__ == "__main__":
    main()
