"""
dagster_pipeline.py
===================
Dagster orchestration for Premier League Analytics.

Assets:
  fixture_urls   → scrape match URLs for a team
  match_events   → scrape + store events for each match
  season_summary → verify data completeness in DB

Schedule:
  daily_scrape → runs every day at 08:00 UTC

UI:
  http://localhost:3000
"""

import os
import sys
import time
import logging
from datetime import datetime

sys.path.insert(0, os.path.dirname(__file__))

from dagster import (
    asset,
    define_asset_job,
    AssetSelection,
    AssetExecutionContext,
    ScheduleDefinition,
    Definitions,
    Config,
)
from dotenv import load_dotenv

load_dotenv()

import db
import scraper
from teams import PREMIER_LEAGUE_TEAMS, SEASONS

logger = logging.getLogger(__name__)


# ── Config ────────────────────────────────────────────────────────────────────

class ScrapeConfig(Config):
    team_name:    str = "Liverpool"
    season_label: str = "2025/2026"


# ── Assets ────────────────────────────────────────────────────────────────────

@asset(group_name="ingestion",
       description="Scrape all fixture URLs for a PL team from WhoScored")
def fixture_urls(context: AssetExecutionContext, config: ScrapeConfig) -> list[str]:
    """Return all match URLs from a team's WhoScored fixtures page."""
    context.log.info(f"Scraping fixtures: {config.team_name} — {config.season_label}")

    driver = scraper.build_driver(headless=True)
    try:
        urls = scraper.scrape_fixture_urls(config.team_name, driver)
    finally:
        driver.quit()

    context.log.info(f"Found {len(urls)} URLs")
    context.add_output_metadata({"url_count": len(urls), "team": config.team_name})
    return urls


# ✅ Remove deps=[fixture_urls] — Dagster infers dependency from the parameter name
@asset(group_name="ingestion",
       description="Scrape each match and store events in Supabase")
def match_events(
    context: AssetExecutionContext,
    config: ScrapeConfig,
    fixture_urls: list[str],       # ← dependency inferred from here automatically
) -> None:
    """Scrape each match URL and insert events into DB."""
    season_id = SEASONS[config.season_label]
    supabase  = db.get_client()
    driver    = scraper.build_driver(headless=True)

    success, skipped, failed = 0, 0, 0

    try:
        for url in fixture_urls:
            match_id = scraper.extract_match_id(url)
            if not match_id:
                failed += 1
                continue

            if db.match_exists(match_id, supabase):
                context.log.info(f"Match {match_id} already in DB — skipping")
                skipped += 1
                continue

            ok = scraper.scrape_and_store(url, season_id, driver, supabase)
            if ok:
                success += 1
            else:
                failed += 1

            time.sleep(5)

    finally:
        driver.quit()

    context.log.info(f"✓ {success} success / {skipped} skipped / {failed} failed")
    context.add_output_metadata({
        "success": success,
        "skipped": skipped,
        "failed":  failed,
        "total":   len(fixture_urls),
    })


# ✅ Same fix here — no deps=, just parameter
@asset(group_name="reporting",
       description="Count matches in DB and log a summary")
def season_summary(
    context: AssetExecutionContext,
    config: ScrapeConfig,
    match_events: None,            # ← ensures this runs after match_events
) -> dict:
    """Verify data completeness for the season."""
    season_id = SEASONS[config.season_label]
    team_id   = PREMIER_LEAGUE_TEAMS[config.team_name]["id"]
    supabase  = db.get_client()

    matches = db.get_matches(supabase, team_id=team_id, season_id=season_id)

    context.log.info(
        f"{config.team_name} {config.season_label}: {len(matches)} matches in DB"
    )
    context.add_output_metadata({
        "team":          config.team_name,
        "season":        config.season_label,
        "matches_in_db": len(matches),
        "checked_at":    datetime.utcnow().isoformat(),
    })
    return {"matches": len(matches)}


# ── Job ───────────────────────────────────────────────────────────────────────

scrape_job = define_asset_job(
    name="scrape_team_season",
    selection=AssetSelection.assets(fixture_urls, match_events, season_summary),
    description="Full pipeline: scrape fixtures → store events → verify",
)


# ── Schedule ──────────────────────────────────────────────────────────────────

daily_scrape = ScheduleDefinition(
    job=scrape_job,
    cron_schedule="0 8 * * *",
    name="daily_liverpool_scrape",
    run_config={
        "ops": {
            "fixture_urls":   {"config": {"team_name": "Liverpool", "season_label": "2025/2026"}},
            "match_events":   {"config": {"team_name": "Liverpool", "season_label": "2025/2026"}},
            "season_summary": {"config": {"team_name": "Liverpool", "season_label": "2025/2026"}},
        }
    },
)


# ── Definitions ───────────────────────────────────────────────────────────────

defs = Definitions(
    assets=[fixture_urls, match_events, season_summary],
    jobs=[scrape_job],
    schedules=[daily_scrape],
)