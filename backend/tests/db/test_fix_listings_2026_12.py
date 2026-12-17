from datetime import date

import pytest
from sqlalchemy import insert, select

import app.db.fix_listings_2026_12 as fix_module
from app.db.fix_listings_2026_12 import REDO_FROM, add_listings, rename_label_vie
from app.db.models import Asset, BulletinPrice, BulletinTransaction

REFERENCES = [
    {"symbol": "TQM", "asset": "TAQA MOROCCO", "type": "Stock", "exchange": "CSE", "sector": "Electricité", "sector_abbreviation": "ELC"},
    {"symbol": "SOT", "asset": "SOTHEMA", "type": "Stock", "exchange": "CSE", "sector": "Industrie Pharmaceutique", "sector_abbreviation": "PHA"},
    {"symbol": "STR", "asset": "STROC INDUSTRIE", "type": "Stock", "exchange": "CSE", "sector": "Ingénieries", "sector_abbreviation": "IBE"},
    {"symbol": "LBV", "asset": "LABEL VIE", "type": "Stock", "exchange": "CSE", "sector": "Distributeurs", "sector_abbreviation": "DIS"},
]


def _seed(engine, assets=REFERENCES) -> None:
    with engine.begin() as conn:
        conn.execute(insert(Asset), assets)
        conn.execute(
            insert(BulletinPrice),
            [
                {"date": date(2026, 12, 12), "isin": "MA0000011801", "asset": "LABEL VIE", "close": 4000.0},
                {"date": date(2026, 12, 12), "isin": "MA0000012205", "asset": "TAQA MOROCCO", "close": 1200.0},
            ],
        )
        conn.execute(insert(BulletinTransaction), [{"date": date(2026, 12, 12), "asset": "LABEL VIE", "price": 4000.0}])


def _assets(engine) -> dict[str, tuple]:
    with engine.connect() as conn:
        rows = conn.execute(select(Asset.symbol, Asset.asset, Asset.sector_abbreviation, Asset.type))
        return {row.symbol: (row.asset, row.sector_abbreviation, row.type) for row in rows}


@pytest.mark.postgres
def test_add_listings_copies_the_sector_of_a_listed_peer(pg_engine):
    _seed(pg_engine)

    with pg_engine.begin() as conn:
        add_listings(conn)
        add_listings(conn)

    assets = _assets(pg_engine)
    assert assets["NRJ"] == ("JET ENERGY", "ELC", "Stock")
    assert assets["LPH"] == ("LAPROPHAN", "PHA", "Stock")
    assert assets["WTC"] == ("WATEC", "IBE", "Stock")
    assert len(assets) == 7


@pytest.mark.postgres
def test_add_listings_needs_the_peer_in_the_assets_table(pg_engine):
    _seed(pg_engine, REFERENCES[1:])

    with pytest.raises(LookupError, match="TAQA MOROCCO"), pg_engine.begin() as conn:
        add_listings(conn)


@pytest.mark.postgres
def test_rename_label_vie_moves_its_history_to_the_new_name_and_isin(pg_engine):
    _seed(pg_engine)

    with pg_engine.begin() as conn:
        counts = rename_label_vie(conn)
        again = rename_label_vie(conn)

    assert counts == {"assets": 1, "bulletin_prices": 1, "bulletin_transactions": 1}
    assert again == {"assets": 0, "bulletin_prices": 0, "bulletin_transactions": 0}
    assets = _assets(pg_engine)
    assert "LBV" not in assets
    assert assets["LBG"][0] == "LABEL VIE GROUPE"
    with pg_engine.connect() as conn:
        prices = conn.execute(select(BulletinPrice.isin, BulletinPrice.asset).order_by(BulletinPrice.close)).all()
        transaction = conn.execute(select(BulletinTransaction.asset)).scalar_one()
    assert prices == [("MA0000012205", "TAQA MOROCCO"), ("MA0000012908", "LABEL VIE GROUPE")]
    assert transaction == "LABEL VIE GROUPE"


@pytest.mark.postgres
def test_rename_label_vie_needs_its_symbol_in_the_assets_table(pg_engine):
    _seed(pg_engine, REFERENCES[:3])

    with pytest.raises(LookupError, match="LABEL VIE"), pg_engine.begin() as conn:
        rename_label_vie(conn)


@pytest.mark.postgres
def test_main_fixes_the_tables_then_extracts_again_and_normalizes(pg_engine, monkeypatch):
    _seed(pg_engine)
    calls = []
    monkeypatch.setattr(fix_module, "get_engine", lambda: pg_engine)
    monkeypatch.setattr(fix_module.extract_reports, "main", lambda redo_from: calls.append(redo_from) or 17)
    monkeypatch.setattr(fix_module.process_market, "main", lambda: calls.append("process_market"))

    assert fix_module.main() == 17
    assert calls == [REDO_FROM, "process_market"]
    assert "NRJ" in _assets(pg_engine)


@pytest.mark.postgres
def test_rename_label_vie_also_fixes_a_row_renamed_under_the_old_symbol(pg_engine):
    renamed_earlier = {**REFERENCES[3], "asset": "LABEL VIE GROUPE"}
    _seed(pg_engine, [*REFERENCES[:3], renamed_earlier])

    with pg_engine.begin() as conn:
        counts = rename_label_vie(conn)

    assert counts["assets"] == 1
    assert _assets(pg_engine)["LBG"] == ("LABEL VIE GROUPE", "DIS", "Stock")
