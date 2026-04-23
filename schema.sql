-- =============================================
-- Premier League Analytics - Reset & Rebuild
-- =============================================

-- Drop tables in correct order (to avoid FK conflicts)
DROP TABLE IF EXISTS match_events CASCADE;
DROP TABLE IF EXISTS players CASCADE;
DROP TABLE IF EXISTS matches CASCADE;
DROP TABLE IF EXISTS teams CASCADE;
DROP TABLE IF EXISTS seasons CASCADE;

-- =============================================
-- Recreate Tables
-- =============================================

CREATE TABLE teams (
    id      INT  PRIMARY KEY,
    name    TEXT NOT NULL,
    slug    TEXT NOT NULL
);

CREATE TABLE seasons (
    id      INT  PRIMARY KEY,        -- e.g. 2025 for "2024/2025"
    label   TEXT UNIQUE NOT NULL     -- e.g. "2024/2025"
);

CREATE TABLE matches (
    id              INT  PRIMARY KEY,
    season_id       INT  REFERENCES seasons(id),
    home_team_id    INT  REFERENCES teams(id),
    away_team_id    INT  REFERENCES teams(id),
    home_score      INT,
    away_score      INT,
    date            DATE,
    whoscored_url   TEXT
);

CREATE TABLE players (
    player_id   INT  PRIMARY KEY,
    name        TEXT NOT NULL,
    team_id     INT  REFERENCES teams(id),
    position    TEXT,
    age         INT,
    shirt_no    INT,
    height      FLOAT,
    weight      FLOAT
);

CREATE TABLE match_events (
    id                          INT,
    event_id                    INT,
    match_id                    INT  REFERENCES matches(id),
    minute                      INT,
    second                      FLOAT,
    team_id                     INT  REFERENCES teams(id),
    player_id                   INT  REFERENCES players(player_id),
    x                           FLOAT,
    y                           FLOAT,
    end_x                       FLOAT,
    end_y                       FLOAT,
    blocked_x                   FLOAT,
    blocked_y                   FLOAT,
    goal_mouth_z                FLOAT,
    goal_mouth_y                FLOAT,
    qualifiers                  JSONB,
    is_touch                    BOOLEAN DEFAULT FALSE,
    is_shot                     BOOLEAN DEFAULT FALSE,
    is_goal                     BOOLEAN DEFAULT FALSE,
    card_type                   BOOLEAN DEFAULT FALSE,
    type_display_name           TEXT,
    outcome_type_display_name   TEXT,
    period_display_name         TEXT,
    PRIMARY KEY (id, match_id)
);

-- =============================================
-- Indexes
-- =============================================

CREATE INDEX idx_events_match    ON match_events(match_id);
CREATE INDEX idx_events_player   ON match_events(player_id);
CREATE INDEX idx_events_team     ON match_events(team_id);
CREATE INDEX idx_events_is_shot  ON match_events(is_shot) WHERE is_shot = TRUE;
CREATE INDEX idx_events_is_goal  ON match_events(is_goal) WHERE is_goal = TRUE;
CREATE INDEX idx_matches_season  ON matches(season_id);