"""
FastAPI Backend
===============
Endpoints:
  GET  /teams              → list all PL teams
  GET  /seasons            → list all seasons
  POST /scrape/team        → scrape full team season
  POST /scrape/match       → scrape single match URL
  GET  /matches            → list matches (filter by team/season)
  GET  /players/{team_id} → list players for a team
  GET  /stats/{team_id}/{season_id} → player season stats
  GET  /events/{match_id} → all events for one match
"""

import logging
import time
from contextlib import asynccontextmanager

from fastapi import FastAPI, BackgroundTasks, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

import db
import scraper
from teams import PREMIER_LEAGUE_TEAMS, SEASONS

logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(name)s | %(message)s")
logger = logging.getLogger(__name__)

supabase = db.get_client()


# ── Startup ───────────────────────────────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Seeding teams and seasons...")
    db.seed_teams(supabase)
    db.seed_seasons(supabase)
    yield

app = FastAPI(title="Premier League Analytics API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Request schemas ────────────────────────────────────────────────────────────

class ScrapeTeamRequest(BaseModel):
    team_name: str
    season_label: str   # e.g. "2024/2025"

class ScrapeMatchRequest(BaseModel):
    url: str
    season_label: str


# ── Background jobs ────────────────────────────────────────────────────────────

def run_team_scrape(team_name: str, season_label: str):
    season_id = SEASONS[season_label]
    driver = scraper.build_driver(headless=True)
    try:
        urls = scraper.scrape_fixture_urls(team_name, driver)
        success, failed = 0, 0
        for url in urls:
            ok = scraper.scrape_and_store(url, season_id, driver, supabase)
            if ok:
                success += 1
            else:
                failed += 1
            time.sleep(5)
        logger.info("Team scrape done — %d success / %d failed", success, failed)
    finally:
        driver.quit()


def run_match_scrape(url: str, season_label: str):
    season_id = SEASONS[season_label]
    driver = scraper.build_driver(headless=True)
    try:
        scraper.scrape_and_store(url, season_id, driver, supabase)
    finally:
        driver.quit()


# ── Routes ─────────────────────────────────────────────────────────────────────

@app.get("/teams")
def list_teams():
    return [{"name": name, **info} for name, info in PREMIER_LEAGUE_TEAMS.items()]


@app.get("/seasons")
def list_seasons():
    return [{"label": label, "id": sid} for label, sid in SEASONS.items()]


@app.post("/scrape/team", status_code=202)
def scrape_team(req: ScrapeTeamRequest, background_tasks: BackgroundTasks):
    if req.team_name not in PREMIER_LEAGUE_TEAMS:
        raise HTTPException(400, f"Unknown team: {req.team_name}")
    if req.season_label not in SEASONS:
        raise HTTPException(400, f"Unknown season: {req.season_label}")

    background_tasks.add_task(run_team_scrape, req.team_name, req.season_label)
    return {"status": "started", "team": req.team_name, "season": req.season_label}


@app.post("/scrape/match", status_code=202)
def scrape_match(req: ScrapeMatchRequest, background_tasks: BackgroundTasks):
    if req.season_label not in SEASONS:
        raise HTTPException(400, f"Unknown season: {req.season_label}")
    if not scraper.extract_match_id(req.url):
        raise HTTPException(400, "Invalid WhoScored match URL")

    background_tasks.add_task(run_match_scrape, req.url, req.season_label)
    return {"status": "started", "url": req.url}


@app.get("/matches")
def list_matches(team_id: int | None = None, season_id: int | None = None):
    return db.get_matches(supabase, team_id=team_id, season_id=season_id)


@app.get("/players/{team_id}")
def list_players(team_id: int):
    return db.get_players(supabase, team_id=team_id)


@app.get("/stats/{team_id}/{season_id}")
def player_stats(team_id: int, season_id: int):
    return db.get_player_season_stats(supabase, team_id=team_id, season_id=season_id)


@app.get("/events/{match_id}")
def match_events(match_id: int):
    return db.get_match_events(supabase, match_id=match_id)


@app.get("/health")
def health():
    return {"status": "ok"}
