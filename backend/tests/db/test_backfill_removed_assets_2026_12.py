from datetime import date

import pytest
from sqlalchemy import insert, select

import app.db.backfill_removed_assets_2026_12 as backfill_module
from app.db.backfill_removed_assets_2026_12 import REMOVED_LISTINGS, add_removed_assets
from app.db.models import Asset

PEERS = [
    {"symbol": "SLF", "asset": "SALAFIN", "type": "Stock", "exchange": "CSE", "sector": "Sociétés de financement", "sector_abbreviation": "SFA"},
    {"symbol": "GAZ", "asset": "AFRIQUIA GAZ", "type": "Stock", "exchange": "CSE", "sector": "Pétrole et Gaz", "sector_abbreviation": "PEG"},
    {"symbol": "STR", "asset": "STROC INDUSTRIE", "type": "Stock", "exchange": "CSE", "sector": "Ingénieries", "sector_abbreviation": "IBE"},
    {"symbol": "CMA", "asset": "CIMENTS DU MAROC", "type": "Stock", "exchange": "CSE", "sector": "Bâtiment", "sector_abbreviation": "BMC"},
    {"symbol": "LES", "asset": "LESIEUR CRISTAL", "type": "Stock", "exchange": "CSE", "sector": "Agroalimentaire", "sector_abbreviation": "AGR"},
    {"symbol": "TQM", "asset": "TAQA MOROCCO", "type": "Stock", "exchange": "CSE", "sector": "Electricité", "sector_abbreviation": "ELC"},
    {"symbol": "CTM", "asset": "CTM", "type": "Stock", "exchange": "CSE", "sector": "Transport", "sector_abbreviation": "TRP"},
]


def _seed(engine, assets=PEERS) -> None:
    with engine.begin() as conn:
        conn.execute(insert(Asset), assets)


def _assets(engine) -> dict[str, tuple]:
    with engine.connect() as conn:
        rows = conn.execute(select(Asset.symbol, Asset.asset, Asset.sector_abbreviation, Asset.sector))
        return {row.symbol: (row.asset, row.sector_abbreviation, row.sector) for row in rows}


@pytest.mark.postgres
def test_add_removed_assets_copies_the_sector_of_a_listed_peer(pg_engine):
    _seed(pg_engine)

    with pg_engine.begin() as conn:
        add_removed_assets(conn)
        add_removed_assets(conn)

    assets = _assets(pg_engine)
    assert assets["SAM"] == ("SAMIR", "PEG", "Pétrole et Gaz")
    assert assets["LYD"] == ("LYDEC", "ELC", "Electricité")
    assert assets["TIM"] == ("TIMAR", "TRP", "Transport")
    assert assets["DIS"] == ("DIAC SALAF", "SFA", "Sociétés de financement")
    assert len(assets) == len(PEERS) + len(REMOVED_LISTINGS)


@pytest.mark.postgres
def test_add_removed_assets_replaces_a_row_under_another_symbol(pg_engine):
    _seed(pg_engine, [*PEERS, {**PEERS[0], "symbol": "OLD", "asset": "SAMIR"}])

    with pg_engine.begin() as conn:
        add_removed_assets(conn)

    assets = _assets(pg_engine)
    assert "OLD" not in assets
    assert assets["SAM"][0] == "SAMIR"


@pytest.mark.postgres
def test_add_removed_assets_needs_a_peer_in_each_sector(pg_engine):
    _seed(pg_engine, PEERS[:-1])

    with pytest.raises(LookupError, match="TRP"), pg_engine.begin() as conn:
        add_removed_assets(conn)


@pytest.mark.postgres
def test_add_removed_assets_refuses_a_symbol_owned_by_another_company(pg_engine):
    _seed(pg_engine, [*PEERS, {**PEERS[0], "symbol": "SAM", "asset": "SAMSUNG"}])

    with pytest.raises(ValueError, match="SAMSUNG"), pg_engine.begin() as conn:
        add_removed_assets(conn)


@pytest.mark.postgres
def test_main_adds_the_assets_then_extracts_everything_again_and_normalizes(pg_engine, monkeypatch):
    _seed(pg_engine)
    calls = []
    monkeypatch.setattr(backfill_module, "get_engine", lambda: pg_engine)
    monkeypatch.setattr(backfill_module.extract_reports, "main", lambda redo_from: calls.append(redo_from) or 2573)
    monkeypatch.setattr(backfill_module.process_market, "main", lambda: calls.append("process_market"))

    assert backfill_module.main() == 2573
    assert calls == [date.min, "process_market"]
    assert "NEX" in _assets(pg_engine)
