import logging
import os

import pandas as pd
from supabase import create_client, Client
from dotenv import load_dotenv

from models import Match, MatchEvent, Player, Season, Team
from teams import PREMIER_LEAGUE_TEAMS, SEASONS

load_dotenv()

logger = logging.getLogger(__name__)


def get_client() -> Client:
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")
    if not url or not key:
        raise ValueError("SUPABASE_URL and SUPABASE_KEY must be set in .env")
    return create_client(url, key)


# ── Seed ──────────────────────────────────────────────────────────────────────

def seed_teams(supabase: Client) -> None:
    teams = [
        Team(id=info["id"], name=name, slug=info["slug"]).model_dump()
        for name, info in PREMIER_LEAGUE_TEAMS.items()
    ]
    supabase.table("teams").upsert(teams).execute()
    logger.info("Teams seeded (%d rows)", len(teams))


def seed_seasons(supabase: Client) -> None:
    seasons = [
        Season(id=season_id, label=label).model_dump()
        for label, season_id in SEASONS.items()
    ]
    supabase.table("seasons").upsert(seasons).execute()
    logger.info("Seasons seeded (%d rows)", len(seasons))


# ── Inserts ───────────────────────────────────────────────────────────────────

def insert_match(match: Match, supabase: Client) -> None:
    supabase.table("matches").upsert(match.model_dump()).execute()
    logger.info("Match %d inserted", match.id)


def insert_players(team_info: list[dict], supabase: Client) -> None:
    # ✅ Upsert both teams first to avoid FK violation on players.team_id
    # This handles opponent teams that aren't in our PL teams list
    teams_to_upsert = [
        {
            "id":   team["team_id"],
            "name": team["name"],
            "slug": team["name"].lower().replace(" ", "-"),
        }
        for team in team_info
    ]
    try:
        supabase.table("teams").upsert(teams_to_upsert).execute()
    except Exception as e:
        logger.warning("Could not upsert teams: %s", e)

    # Now insert players safely
    players = []
    for team in team_info:
        for p in team["players"]:
            try:
                players.append(
                    Player(
                        player_id=p["playerId"],
                        shirt_no=p["shirtNo"],
                        name=p["name"],
                        age=p["age"],
                        position=p["position"],
                        team_id=team["team_id"],
                        height=p.get("height"),
                        weight=p.get("weight"),
                    ).model_dump()
                )
            except Exception as e:
                logger.warning("Skipping player %s: %s", p.get("name"), e)

    if players:
        supabase.table("players").upsert(players).execute()
        logger.info("Players inserted (%d rows)", len(players))


def insert_match_events(df: pd.DataFrame, supabase: Client) -> None:
    events = []
    for row in df.to_dict(orient="records"):
        try:
            events.append(MatchEvent(**row).model_dump())
        except Exception as e:
            logger.warning("Skipping event id=%s: %s", row.get("id"), e)

    if events:
        supabase.table("match_events").upsert(events).execute()
        logger.info("Events inserted (%d rows)", len(events))


# ── Queries ───────────────────────────────────────────────────────────────────

def match_exists(match_id: int, supabase: Client) -> bool:
    res = (
        supabase.table("match_events")
        .select("id", count="exact")
        .eq("match_id", match_id)
        .limit(1)
        .execute()
    )
    return res.count > 0


def get_matches(supabase: Client, team_id: int | None = None, season_id: int | None = None) -> list[dict]:
    query = supabase.table("matches").select("*")
    if team_id:
        query = query.or_(f"home_team_id.eq.{team_id},away_team_id.eq.{team_id}")
    if season_id:
        query = query.eq("season_id", season_id)

    rows = query.order("date", desc=True).execute().data
    if not rows:
        return rows

    # Fetch all team names in one query then map by id
    all_team_ids = list({r["home_team_id"] for r in rows} | {r["away_team_id"] for r in rows})
    teams_data   = supabase.table("teams").select("id, name").in_("id", all_team_ids).execute().data
    team_map     = {t["id"]: t["name"] for t in teams_data}

    for row in rows:
        row["home_team_name"] = team_map.get(row["home_team_id"], str(row["home_team_id"]))
        row["away_team_name"] = team_map.get(row["away_team_id"], str(row["away_team_id"]))

    return rows


def get_players(supabase: Client, team_id: int) -> list[dict]:
    return (
        supabase.table("players")
        .select("*")
        .eq("team_id", team_id)
        .execute()
        .data
    )


def get_player_season_stats(supabase: Client, team_id: int, season_id: int) -> list[dict]:
    match_ids = [
        m["id"] for m in get_matches(supabase, team_id=team_id, season_id=season_id)
    ]
    if not match_ids:
        return []

    res = (
        supabase.table("match_events")
        .select("player_id, is_goal, is_shot, is_touch, type_display_name")
        .in_("match_id", match_ids)
        .eq("team_id", team_id)
        .execute()
        .data
    )

    df = pd.DataFrame(res)
    if df.empty:
        return []

    stats = (
        df.groupby("player_id")
        .agg(
            touches=("is_touch", "sum"),
            shots=("is_shot", "sum"),
            goals=("is_goal", "sum"),
            passes=("type_display_name", lambda x: (x == "Pass").sum()),
            tackles=("type_display_name", lambda x: (x == "Tackle").sum()),
        )
        .reset_index()
    )
    stats["shot_accuracy"] = (stats["goals"] / stats["shots"].replace(0, float("nan")) * 100).round(1)
    stats["shot_accuracy"] = stats["shot_accuracy"].fillna(0)  # nan → 0
    return stats.to_dict(orient="records")


def get_match_events(supabase: Client, match_id: int) -> list[dict]:
    page_size = 1000
    start = 0
    all_rows = []

    while True:
        res = (
            supabase.table("match_events")
            .select("*")
            .eq("match_id", match_id)
            .order("minute")
            .order("second")
            .range(start, start + page_size - 1)
            .execute()
        )

        rows = res.data or []
        if not rows:
            break

        all_rows.extend(rows)

        if len(rows) < page_size:
            break

        start += page_size

    return all_rows