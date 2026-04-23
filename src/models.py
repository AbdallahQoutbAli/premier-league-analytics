from pydantic import BaseModel, Field
from typing import Any, Optional


class Team(BaseModel):
    id:   int
    name: str
    slug: str


class Season(BaseModel):
    id:    int
    label: str


class Match(BaseModel):
    id:           int
    season_id:    int
    home_team_id: int
    away_team_id: int
    home_score:   Optional[int] = None
    away_score:   Optional[int] = None
    date:         Optional[str] = None
    whoscored_url: str


class Player(BaseModel):
    player_id: int
    name:      str
    team_id:   int
    position:  str
    age:       int
    shirt_no:  int
    height:    Optional[float] = None
    weight:    Optional[float] = None


class MatchEvent(BaseModel):
    id:       int   # BIGINT in DB — Python int handles any size
    event_id: int   # BIGINT in DB
    match_id: int
    minute:   int
    second:   Optional[float] = 0.0

    team_id:   int
    player_id: Optional[int] = None

    x:     Optional[float] = None
    y:     Optional[float] = None
    end_x: Optional[float] = None
    end_y: Optional[float] = None

    blocked_x:    Optional[float] = None
    blocked_y:    Optional[float] = None
    goal_mouth_z: Optional[float] = None
    goal_mouth_y: Optional[float] = None

    qualifiers: list[Any] = Field(default_factory=list)

    is_touch: bool = False
    is_shot:  bool = False
    is_goal:  bool = False
    card_type: bool = False

    type_display_name:         str
    outcome_type_display_name: str
    period_display_name:       str