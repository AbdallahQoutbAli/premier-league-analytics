"""
Scraper module
==============
Responsibilities:
  1. scrape_fixture_urls()  → get all match URLs for a team page
  2. scrape_raw_match()     → fetch raw matchCentreData JSON for one match
  3. transform_events()     → clean raw events → DataFrame
  4. scrape_and_store()     → orchestrates everything + DB inserts
"""

import json
import logging
import re
import time
from typing import Optional

import numpy as np
import pandas as pd
from bs4 import BeautifulSoup
from selenium import webdriver
from selenium.webdriver.chrome.options import Options
from selenium.webdriver.common.by import By
from selenium.webdriver.support.ui import WebDriverWait
from selenium.webdriver.support import expected_conditions as EC

import db
from models import Match
from teams import PREMIER_LEAGUE_TEAMS, SEASONS

logger = logging.getLogger(__name__)


# ── Driver ────────────────────────────────────────────────────────────────────

def build_driver(headless: bool = True) -> webdriver.Chrome:
    options = Options()
    if headless:
        options.add_argument("--headless=new")
    options.add_argument("--no-sandbox")
    options.add_argument("--disable-dev-shm-usage")
    options.add_argument("--disable-blink-features=AutomationControlled")
    options.add_experimental_option("excludeSwitches", ["enable-automation"])
    options.add_experimental_option("useAutomationExtension", False)
    options.add_argument(
        "user-agent=Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
    )
    return webdriver.Chrome(options=options)


# ── URL helpers ───────────────────────────────────────────────────────────────

def extract_match_id(url: str) -> Optional[int]:
    # case-insensitive — WhoScored uses /matches/ (lowercase) in newer URLs
    match = re.search(r"/matches/(\d+)/", url, re.IGNORECASE)
    return int(match.group(1)) if match else None


def scrape_fixture_urls(team_name: str, driver: webdriver.Chrome) -> list[str]:
    """Return match URLs from a team's fixtures page."""
    team = PREMIER_LEAGUE_TEAMS.get(team_name)
    if not team:
        raise ValueError(f"Unknown team: {team_name}")

    fixtures_url = f"https://www.whoscored.com/Teams/{team['id']}/Fixtures/{team['slug']}"
    logger.info("Loading fixtures page: %s", fixtures_url)

    driver.get(fixtures_url)

    # Wait up to 15s for any match link to appear
    try:
        WebDriverWait(driver, 15).until(
            EC.presence_of_element_located((By.CSS_SELECTOR, 'a[href*="/live/"]'))
        )
    except Exception:
        logger.warning("Timed out waiting for match links — trying anyway")

    time.sleep(3)   # extra buffer for JS rendering

    soup = BeautifulSoup(driver.page_source, "html.parser")
    all_anchors = soup.select('a[href*="/live/"]')

    # Debug — log total found before filtering
    logger.info("Total /live/ links on page: %d", len(all_anchors))

    # Build keyword from slug — "England-Liverpool" → "liverpool"
    # "England-Manchester-City" → "manchester-city"
    keyword = team["slug"].split("-", 1)[1].lower()
    logger.info("Filtering by keyword: '%s'", keyword)

    all_hrefs = [a.attrs["href"] for a in all_anchors]

    # Log first 5 hrefs for debugging
    for href in all_hrefs[:5]:
        logger.info("  Sample href: %s", href)

    filtered = list({
        "https://www.whoscored.com" + href
        for href in all_hrefs
        if keyword in href.lower()
    })

    # Fallback: if keyword filter removed everything, return all (with warning)
    if not filtered and all_hrefs:
        logger.warning(
            "Keyword '%s' filtered out all %d URLs — returning unfiltered list",
            keyword, len(all_hrefs)
        )
        filtered = list({
            "https://www.whoscored.com" + href
            for href in all_hrefs
        })

    logger.info("Found %d match URLs for %s", len(filtered), team_name)
    return filtered


# ── Raw scrape ────────────────────────────────────────────────────────────────

def scrape_raw_match(url: str, driver: webdriver.Chrome) -> Optional[dict]:
    """Return raw matchCentreData dict, or None if page is invalid."""
    logger.info("Scraping: %s", url)
    driver.get(url)
    time.sleep(5)

    soup = BeautifulSoup(driver.page_source, "html.parser")
    element = soup.select_one('script:-soup-contains("matchCentreData")')

    if not element or "matchCentreData: " not in element.text:
        logger.warning("matchCentreData not found at: %s", url)
        return None

    try:
        return json.loads(
            element.text.split("matchCentreData: ")[1].split(",\n")[0]
        )
    except (IndexError, json.JSONDecodeError) as e:
        logger.error("Failed to parse matchCentreData at %s: %s", url, e)
        return None


# ── Transform ─────────────────────────────────────────────────────────────────

RENAME_MAP = {
    "eventId":       "event_id",
    "outcomeType":   "outcome_type",
    "isTouch":       "is_touch",
    "playerId":      "player_id",
    "teamId":        "team_id",
    "endX":          "end_x",
    "endY":          "end_y",
    "blockedX":      "blocked_x",
    "blockedY":      "blocked_y",
    "goalMouthZ":    "goal_mouth_z",
    "goalMouthY":    "goal_mouth_y",
    "isShot":        "is_shot",
    "cardType":      "card_type",
    "isGoal":        "is_goal",
}

FINAL_COLS = [
    "id", "event_id", "match_id", "minute", "second",
    "team_id", "player_id", "x", "y", "end_x", "end_y",
    "qualifiers", "is_touch", "blocked_x", "blocked_y",
    "goal_mouth_z", "goal_mouth_y", "is_shot", "card_type", "is_goal",
    "type_display_name", "outcome_type_display_name", "period_display_name",
]


def transform_events(raw_events: list[dict], match_id: int) -> pd.DataFrame:
    """Clean raw events list into a typed DataFrame ready for DB insert."""
    df = pd.DataFrame(raw_events)

    df.dropna(subset=["playerId"], inplace=True)
    df = df.where(pd.notnull(df), None)

    df.rename(columns=RENAME_MAP, inplace=True)

    df["period_display_name"]       = df["period"].apply(lambda x: x["displayName"])
    df["type_display_name"]         = df["type"].apply(lambda x: x["displayName"])
    df["outcome_type_display_name"] = df["outcome_type"].apply(lambda x: x["displayName"])

    df["match_id"] = match_id

    for col, default in [("is_goal", False), ("card_type", False), ("is_shot", False)]:
        if col not in df.columns:
            df[col] = default

    df = df[df["type_display_name"] != "OffsideGiven"]

    existing = [c for c in FINAL_COLS if c in df.columns]
    df = df[existing]

    for col in ["id", "event_id", "minute", "team_id", "player_id", "match_id"]:
        if col in df.columns:
            df[col] = df[col].astype("Int64")

    for col in ["second", "x", "y", "end_x", "end_y"]:
        if col in df.columns:
            df[col] = df[col].astype(float)

    for col in ["is_goal", "is_shot", "card_type"]:
        if col in df.columns:
            df[col] = df[col].fillna(False).astype(bool)

    for col in df.select_dtypes(include=[np.floating]).columns:
        df[col] = np.where(np.isnan(df[col]), None, df[col])

    return df


# ── Team info ─────────────────────────────────────────────────────────────────

def extract_team_info(matchdic: dict) -> list[dict]:
    teams = []
    for side in ("home", "away"):
        teams.append({
            "team_id":      matchdic[side]["teamId"],
            "name":         matchdic[side]["name"],
            "country_name": matchdic[side]["countryName"],
            "manager_name": matchdic[side]["managerName"],
            "players":      matchdic[side]["players"],
        })
    return teams


def extract_match_meta(matchdic: dict, url: str, season_id: int, match_id: int) -> Match:
    scores = matchdic.get("score", "0 : 0").split(" : ")
    return Match(
        id=match_id,
        season_id=season_id,
        home_team_id=matchdic["home"]["teamId"],
        away_team_id=matchdic["away"]["teamId"],
        home_score=int(scores[0]) if len(scores) == 2 else None,
        away_score=int(scores[1]) if len(scores) == 2 else None,
        date=matchdic.get("startTime", "").split("T")[0] or None,
        whoscored_url=url,
    )


# ── Orchestrator ──────────────────────────────────────────────────────────────

def scrape_and_store(
    url: str,
    season_id: int,
    driver: webdriver.Chrome,
    supabase,
    skip_existing: bool = True,
) -> bool:
    match_id = extract_match_id(url)
    if not match_id:
        logger.error("Could not extract match_id from: %s", url)
        return False

    if skip_existing and db.match_exists(match_id, supabase):
        logger.info("Match %d already in DB — skipping", match_id)
        return False

    raw = scrape_raw_match(url, driver)
    if not raw:
        return False

    try:
        match = extract_match_meta(raw, url, season_id, match_id)
        db.insert_match(match, supabase)
    except Exception as e:
        logger.error("Failed to insert match meta for %d: %s", match_id, e)
        return False

    team_info = extract_team_info(raw)
    db.insert_players(team_info, supabase)

    try:
        df = transform_events(raw["events"], match_id)
        db.insert_match_events(df, supabase)
    except Exception as e:
        logger.error("Failed to insert events for match %d: %s", match_id, e)
        return False

    logger.info("✓ Match %d stored successfully", match_id)
    return True