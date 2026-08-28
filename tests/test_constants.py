from src.constants import (
    ASSETS,
    BALANCE_SHEET_COLUMNS,
    CASH_FLOW_COLUMNS,
    INCOME_STATEMENT_COLUMNS,
    ISIN_CHANGE,
    NAME_CHANGE,
    REMOVED_ASSETS,
    SYMBOLS_INDUSTRY,
    TABLE_TITLES_DAILY,
)

KNOWN_INDUSTRIES = {"Banking", "Insurance", "Real_Estate", "Other"}


def test_no_isin_overlap_between_assets_and_removed_assets():
    assert set(ASSETS.keys()).isdisjoint(REMOVED_ASSETS.keys())


def test_no_duplicate_asset_names_in_assets():
    names = list(ASSETS.values())
    assert len(names) == len(set(names))


def test_no_duplicate_asset_names_in_removed_assets():
    names = list(REMOVED_ASSETS.values())
    assert len(names) == len(set(names))


def test_isin_change_targets_are_currently_listed():
    for old_isin, new_isin in ISIN_CHANGE.items():
        assert new_isin in ASSETS, f"{old_isin} -> {new_isin}: {new_isin} not in ASSETS"


def test_name_change_targets_are_currently_listed_or_renamed_again():
    all_current_or_past_names = set(ASSETS.values()) | set(NAME_CHANGE.values())
    for old_name, new_name in NAME_CHANGE.items():
        assert new_name in all_current_or_past_names, (
            f"{old_name} -> {new_name} not reachable"
        )


def test_symbols_industry_values_are_known_industries():
    for symbol, industry in SYMBOLS_INDUSTRY.items():
        assert industry in KNOWN_INDUSTRIES, f"{symbol}: unknown industry {industry}"


def test_symbols_industry_has_no_duplicate_symbols():
    symbols = list(SYMBOLS_INDUSTRY.keys())
    assert len(symbols) == len(set(symbols))


def test_financial_statement_column_maps_cover_same_industries():
    income_industries = set(INCOME_STATEMENT_COLUMNS.keys())
    balance_industries = set(BALANCE_SHEET_COLUMNS.keys())
    cash_flow_industries = set(CASH_FLOW_COLUMNS.keys())

    assert (
        income_industries
        == balance_industries
        == cash_flow_industries
        == KNOWN_INDUSTRIES
    )


def test_financial_statement_column_maps_cover_industries_in_use():
    used_industries = set(SYMBOLS_INDUSTRY.values())
    assert used_industries.issubset(set(INCOME_STATEMENT_COLUMNS.keys()))


def test_income_statement_columns_have_required_sub_groups():
    required = {"statement", "total_revenue", "oper_income", "net_income"}
    for industry, columns in INCOME_STATEMENT_COLUMNS.items():
        assert required.issubset(columns.keys()), f"{industry} missing sub-groups"
        for group in required:
            assert isinstance(columns[group], list) and len(columns[group]) > 0


def test_balance_sheet_columns_have_required_sub_groups():
    required = {"statement", "total_assets", "total_liabilities", "total_equity"}
    for industry, columns in BALANCE_SHEET_COLUMNS.items():
        assert required.issubset(columns.keys()), f"{industry} missing sub-groups"
        for group in required:
            assert isinstance(columns[group], list) and len(columns[group]) > 0


def test_cash_flow_columns_have_required_sub_groups():
    required = {"statement", "cash_operating", "cash_investing", "cash_financing"}
    for industry, columns in CASH_FLOW_COLUMNS.items():
        assert required.issubset(columns.keys()), f"{industry} missing sub-groups"
        for group in required:
            assert isinstance(columns[group], list) and len(columns[group]) > 0


def test_table_titles_daily_has_expected_sections():
    assert set(TABLE_TITLES_DAILY.keys()) == {
        "ASSET_OHLC",
        "ASSET_TRANSACTIONS",
        "INDEX_PRICE",
    }


def test_table_titles_daily_variants_are_non_empty():
    for section, variants in TABLE_TITLES_DAILY.items():
        assert len(variants) > 0, f"{section} has no title variants"
        for variant in variants:
            assert isinstance(variant, str) and variant.strip()
