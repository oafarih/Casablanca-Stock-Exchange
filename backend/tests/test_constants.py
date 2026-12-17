from datetime import date

from app.constants import (
    ASSETS,
    ISIN_CHANGE,
    NAME_CHANGE,
    REMOVED_ASSETS,
    SYMBOL_CHANGE,
    TABLE_TITLES_DAILY,
)


def test_no_isin_overlap_between_assets_and_removed_assets():
    assert set(ASSETS.keys()).isdisjoint(REMOVED_ASSETS.keys())


def test_no_duplicate_asset_names_in_assets():
    names = list(ASSETS.values())
    assert len(names) == len(set(names))


def test_no_duplicate_asset_names_in_removed_assets():
    names = list(REMOVED_ASSETS.values())
    assert len(names) == len(set(names))


def test_isin_change_targets_are_currently_listed():
    for old_isin, (new_isin, _) in ISIN_CHANGE.items():
        assert new_isin in ASSETS, f"{old_isin} -> {new_isin}: {new_isin} not in ASSETS"


def test_name_change_targets_are_currently_listed_or_renamed_again():
    all_current_or_past_names = set(ASSETS.values()) | {new for new, _ in NAME_CHANGE.values()}
    for old_name, (new_name, _) in NAME_CHANGE.items():
        assert new_name in all_current_or_past_names, (
            f"{old_name} -> {new_name} not reachable"
        )


def test_change_dates_are_iso_dates():
    for changes in (NAME_CHANGE, ISIN_CHANGE, SYMBOL_CHANGE):
        for old, (new, day) in changes.items():
            assert date.fromisoformat(day), f"{old} -> {new} has no valid date"


def test_table_titles_daily_has_expected_sections():
    assert set(TABLE_TITLES_DAILY.keys()) == {
        "PRICES",
        "TRANSACTIONS",
        "INDEX",
    }


def test_table_titles_daily_variants_are_non_empty():
    for section, variants in TABLE_TITLES_DAILY.items():
        assert len(variants) > 0, f"{section} has no title variants"
        for variant in variants:
            assert isinstance(variant, str) and variant.strip()
