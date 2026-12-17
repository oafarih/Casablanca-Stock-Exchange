from datetime import date

from sqlalchemy import Connection, and_, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert

from app.constants import ASSETS, ISIN_CHANGE, NAME_CHANGE
from app.db.models import Asset, BulletinPrice, BulletinTransaction
from app.db.session import get_engine
from app.extract import extract_reports
from app.log import logged
from app.transform import process_market

NEW_LISTINGS = {
    "NRJ": ("MA0000012874", "MA0000012205"),
    "LPH": ("MA0000012882", "MA0000012833"),
    "WTC": ("MA0000012924", "MA0000012056"),
}
COPIED_COLUMNS = ("type", "exchange", "sector", "sector_abbreviation")
OLD_ISIN = "MA0000011801"
OLD_NAME = "LABEL VIE"
NEW_SYMBOL = "LBG"
REDO_FROM = date(2026, 11, 16)


@logged
def add_listings(conn: Connection) -> list[str]:
    for symbol, (isin, like_isin) in NEW_LISTINGS.items():
        columns = [getattr(Asset, column) for column in COPIED_COLUMNS]
        reference = conn.execute(select(*columns).where(Asset.asset == ASSETS[like_isin])).first()
        if reference is None:
            raise LookupError(f"{ASSETS[like_isin]} is missing from the assets table, so {symbol} has no sector to copy")
        values = dict(reference._mapping)
        conn.execute(
            pg_insert(Asset)
            .values(symbol=symbol, asset=ASSETS[isin], **values)
            .on_conflict_do_update(index_elements=[Asset.symbol], set_={"asset": ASSETS[isin], **values})
        )
    return list(NEW_LISTINGS)


@logged
def rename_label_vie(conn: Connection) -> dict[str, int]:
    new_name = NAME_CHANGE[OLD_NAME][0]
    new_isin = ISIN_CHANGE[OLD_ISIN][0]
    assets = conn.execute(
        update(Asset)
        .where(or_(Asset.asset == OLD_NAME, and_(Asset.asset == new_name, Asset.symbol != NEW_SYMBOL)))
        .values(asset=new_name, symbol=NEW_SYMBOL)
    ).rowcount
    if conn.execute(select(Asset.symbol).where(Asset.asset == new_name)).first() is None:
        raise LookupError(f"{OLD_NAME} is missing from the assets table, so {new_name} has no row to rename")
    prices = conn.execute(
        update(BulletinPrice)
        .where(or_(BulletinPrice.asset == OLD_NAME, BulletinPrice.isin == OLD_ISIN))
        .values(asset=new_name, isin=new_isin)
    ).rowcount
    transactions = conn.execute(
        update(BulletinTransaction).where(BulletinTransaction.asset == OLD_NAME).values(asset=new_name)
    ).rowcount
    return {"assets": assets, "bulletin_prices": prices, "bulletin_transactions": transactions}


@logged
def main() -> int:
    engine = get_engine()
    with engine.begin() as conn:
        add_listings(conn)
        rename_label_vie(conn)
    extracted = extract_reports.main(REDO_FROM)
    process_market.main()
    return extracted


if __name__ == "__main__":
    main()
