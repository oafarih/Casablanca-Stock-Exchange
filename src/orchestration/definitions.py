from dagster import (
    AssetSelection,
    DefaultScheduleStatus,
    Definitions,
    ScheduleDefinition,
    define_asset_job,
    load_assets_from_modules,
)

from src.orchestration import assets
from src.orchestration.schedule_utils import should_run_daily, should_run_live

all_assets = load_assets_from_modules([assets])

daily_job = define_asset_job(
    name="daily_pipeline",
    selection=AssetSelection.assets(
        assets.scrape_reports,
        assets.scrape_ohlcv,
        assets.scrape_boursenews,
        assets.scrape_leboursier,
        assets.extract_reports,
        assets.process_market,
        assets.process_fundamental,
    ),
)

monthly_job = define_asset_job(
    name="monthly_pipeline",
    selection=AssetSelection.assets(
        assets.scrape_financials,
        assets.extract_financials,
        assets.scrape_holidays,
    ),
)

live_job = define_asset_job(
    name="live_pipeline",
    selection=AssetSelection.assets(assets.scrape_live_market),
)

daily_schedule = ScheduleDefinition(
    job=daily_job,
    cron_schedule="0 18 * * *",
    execution_timezone="Africa/Casablanca",
    should_execute=should_run_daily,
    default_status=DefaultScheduleStatus.RUNNING,
)

monthly_schedule = ScheduleDefinition(
    job=monthly_job,
    cron_schedule="0 0 1 * *",
    execution_timezone="Africa/Casablanca",
    default_status=DefaultScheduleStatus.RUNNING,
)

live_schedule = ScheduleDefinition(
    job=live_job,
    cron_schedule="*/15 * * * *",
    execution_timezone="Africa/Casablanca",
    should_execute=should_run_live,
    default_status=DefaultScheduleStatus.RUNNING,
)

defs = Definitions(
    assets=all_assets,
    jobs=[daily_job, monthly_job, live_job],
    schedules=[daily_schedule, monthly_schedule, live_schedule],
)
