
"""
Plotly Dash Dashboard — Premier League Analytics
================================================
Tabs:
  1. xG Shot Map            - shots on pitch, sized by estimated xG
  2. Zone Touch Map         - touches aggregated into pitch zones
  3. Player Stats           - per match or full season
  4. Match Timeline         - key events by minute
  5. Progressive Pass Map   - forward passes visualised with arrows
"""

import ast
import math
import os
import requests
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from dash import Dash, dcc, html, Input, Output, State, dash_table, callback, no_update
from dotenv import load_dotenv

load_dotenv()

API_BASE = os.getenv("API_BASE_URL", "http://api:8000")

from teams import PREMIER_LEAGUE_TEAMS, SEASONS

app = Dash(__name__, title="Premier League Analytics")

DARK = "#0f0f23"
CARD = "#1a1a2e"
ACCENT = "#e63946"
GREEN = "#2d7a27"


def pitch_shapes() -> list[dict]:
    line = dict(color="white", width=2)
    return [
        dict(type="rect", x0=0, y0=0, x1=100, y1=100, line=line),
        dict(type="line", x0=50, y0=0, x1=50, y1=100, line=line),
        dict(type="circle", x0=40, y0=37.5, x1=60, y1=62.5, line=line),
        dict(type="rect", x0=0, y0=21.1, x1=17, y1=78.9, line=line),
        dict(type="rect", x0=83, y0=21.1, x1=100, y1=78.9, line=line),
        dict(type="rect", x0=0, y0=36.8, x1=5.8, y1=63.2, line=line),
        dict(type="rect", x0=94.2, y0=36.8, x1=100, y1=63.2, line=line),
        dict(
            type="circle",
            x0=49, y0=49, x1=51, y1=51,
            line=dict(color="white", width=2),
            fillcolor="white",
        ),
    ]


def base_pitch_fig(title: str, height: int = 520) -> go.Figure:
    fig = go.Figure()
    fig.update_layout(
        title=dict(text=title, font=dict(color="white", size=16)),
        shapes=pitch_shapes(),
        xaxis=dict(range=[-2, 102], showgrid=False, zeroline=False, visible=False),
        yaxis=dict(
            range=[-2, 102],
            showgrid=False,
            zeroline=False,
            visible=False,
            scaleanchor="x",
            scaleratio=1,
        ),
        plot_bgcolor=GREEN,
        paper_bgcolor=DARK,
        font_color="white",
        margin=dict(l=10, r=10, t=40, b=10),
        height=height,
        legend=dict(bgcolor=CARD, bordercolor="#444", borderwidth=1),
    )
    return fig


def no_data(msg: str = "No data available"):
    return html.P(msg, style={"color": "#888", "padding": "30px 0", "fontSize": "14px"})


def api_get(path: str, params: dict | None = None):
    try:
        response = requests.get(f"{API_BASE}{path}", params=params, timeout=15)
        response.raise_for_status()
        return response.json()
    except Exception:
        return []


def api_post(path: str, payload: dict):
    try:
        response = requests.post(f"{API_BASE}{path}", json=payload, timeout=8)
        return response
    except Exception as exc:
        return exc


def to_bool_series(series: pd.Series) -> pd.Series:
    truthy = {True, 1, "1", "true", "True", "TRUE", "yes", "Yes"}
    return series.apply(lambda x: x in truthy if pd.notna(x) else False)


def normalize_events_df(raw_events) -> pd.DataFrame:
    if not raw_events:
        return pd.DataFrame()

    df = pd.DataFrame(raw_events)
    if df.empty:
        return df

    expected_cols = [
        "team_id", "player_id", "minute", "x", "y", "end_x", "end_y",
        "is_shot", "is_goal", "is_touch", "type_display_name", "qualifiers"
    ]
    for col in expected_cols:
        if col not in df.columns:
            df[col] = np.nan

    for col in ["team_id", "player_id", "minute", "x", "y", "end_x", "end_y"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    for col in ["is_shot", "is_goal", "is_touch"]:
        df[col] = to_bool_series(df[col])

    df["type_display_name"] = df["type_display_name"].fillna("").astype(str).str.strip()
    return df


def normalize_stats_df(raw_stats) -> pd.DataFrame:
    if not raw_stats:
        return pd.DataFrame()

    df = pd.DataFrame(raw_stats)
    if df.empty:
        return df

    rename_map = {
        "total_goals": "goals",
        "total_shots": "shots",
        "successful_passes": "passes",
        "total_passes": "passes",
        "total_tackles": "tackles",
        "total_touches": "touches",
    }
    df = df.rename(columns={k: v for k, v in rename_map.items() if k in df.columns})

    if "player_id" not in df.columns:
        return pd.DataFrame()

    df["player_id"] = pd.to_numeric(df["player_id"], errors="coerce")

    numeric_cols = ["goals", "shots", "passes", "tackles", "touches"]
    for col in numeric_cols:
        if col not in df.columns:
            df[col] = 0
        df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0)

    df = (
        df.dropna(subset=["player_id"])
          .groupby("player_id", as_index=False)[numeric_cols]
          .sum()
    )

    return df


def build_match_stats_from_events(df: pd.DataFrame, selected_team_id: int) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame(columns=["player_id", "touches", "shots", "goals", "passes", "tackles"])

    working = df.copy()
    working = working[working["team_id"] == selected_team_id]
    working = working.dropna(subset=["player_id"])
    if working.empty:
        return pd.DataFrame(columns=["player_id", "touches", "shots", "goals", "passes", "tackles"])

    working["player_id"] = pd.to_numeric(working["player_id"], errors="coerce")
    working = working.dropna(subset=["player_id"])
    if working.empty:
        return pd.DataFrame(columns=["player_id", "touches", "shots", "goals", "passes", "tackles"])

    working["player_id"] = working["player_id"].astype(int)
    working["is_shot"] = working["is_shot"].fillna(False).astype(bool)
    working["is_goal"] = working["is_goal"].fillna(False).astype(bool)
    working["is_touch"] = working["is_touch"].fillna(False).astype(bool)
    working["type_display_name"] = working["type_display_name"].fillna("").astype(str)

    working["pass_event"] = (working["type_display_name"] == "Pass").astype(int)
    working["tackle_event"] = (working["type_display_name"] == "Tackle").astype(int)
    working["goal_event"] = ((working["is_shot"]) & (working["is_goal"])).astype(int)
    working["shot_event"] = working["is_shot"].astype(int)
    working["touch_event"] = working["is_touch"].astype(int)

    stats_df = (
        working.groupby("player_id", as_index=False)
        .agg(
            touches=("touch_event", "sum"),
            shots=("shot_event", "sum"),
            goals=("goal_event", "sum"),
            passes=("pass_event", "sum"),
            tackles=("tackle_event", "sum"),
        )
    )

    return stats_df


def build_player_map(team_id: int) -> dict:
    players = api_get(f"/players/{team_id}")
    player_map = {}
    for p in players:
        pid = p.get("player_id")
        name = p.get("name")
        if pid is None:
            continue
        try:
            player_map[int(pid)] = name
        except Exception:
            continue
    return player_map


def safe_parse_qualifiers(value):
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return []
    if isinstance(value, list):
        return value
    if isinstance(value, str):
        try:
            return ast.literal_eval(value)
        except Exception:
            return []
    return []


def has_qualifier(qualifiers, name: str) -> bool:
    for q in safe_parse_qualifiers(qualifiers):
        q_type = q.get("type", {})
        if q_type.get("displayName") == name:
            return True
    return False


def estimate_xg(row) -> float:
    x = row.get("x")
    y = row.get("y")
    qualifiers = row.get("qualifiers")

    if pd.isna(x) or pd.isna(y):
        return 0.0

    goal_x = 100
    goal_y = 50

    dx = goal_x - x
    dy = abs(goal_y - y)
    distance = math.sqrt(dx**2 + dy**2)
    centrality = max(0, 1 - (dy / 50))

    xg = 0.02

    if distance <= 8:
        xg += 0.45
    elif distance <= 15:
        xg += 0.25
    elif distance <= 22:
        xg += 0.12
    else:
        xg += 0.04

    xg += 0.18 * centrality

    if has_qualifier(qualifiers, "BigChance"):
        xg += 0.18
    if has_qualifier(qualifiers, "Head"):
        xg -= 0.08
    if has_qualifier(qualifiers, "RightFoot") or has_qualifier(qualifiers, "LeftFoot"):
        xg += 0.03
    if has_qualifier(qualifiers, "FromCorner"):
        xg -= 0.05
    if has_qualifier(qualifiers, "Penalty"):
        return 0.76

    xg = max(0.01, min(xg, 0.95))
    return round(xg, 3)


def is_progressive_pass(row) -> bool:
    if str(row.get("type_display_name", "")) != "Pass":
        return False

    x = row.get("x")
    end_x = row.get("end_x")
    if pd.isna(x) or pd.isna(end_x):
        return False

    return (end_x - x) >= 15


app.layout = html.Div(
    style={
        "backgroundColor": DARK,
        "minHeight": "100vh",
        "fontFamily": "Arial",
    },
    children=[
        html.Div(
            style={
                "backgroundColor": CARD,
                "padding": "18px 40px",
                "borderBottom": f"3px solid {ACCENT}",
            },
            children=[
                html.H1(
                    "⚽ Premier League Analytics",
                    style={"color": "white", "margin": 0, "fontSize": "24px"},
                ),
                html.P(
                    "Powered by Abdallah ALI",
                    style={"color": "#888", "margin": 0, "fontSize": "13px"},
                ),
            ],
        ),
        html.Div(
            style={
                "backgroundColor": CARD,
                "padding": "12px 40px",
                "display": "flex",
                "gap": "16px",
                "flexWrap": "wrap",
                "alignItems": "flex-end",
            },
            children=[
                html.Div([
                    html.Label("Team", style={"color": "#aaa", "fontSize": "11px", "display": "block"}),
                    dcc.Dropdown(
                        id="dd-team",
                        options=[{"label": name, "value": name} for name in PREMIER_LEAGUE_TEAMS],
                        value="Liverpool",
                        clearable=False,
                        style={"width": "180px", "color": "black"},
                    ),
                ]),
                html.Div([
                    html.Label("Season", style={"color": "#aaa", "fontSize": "11px", "display": "block"}),
                    dcc.Dropdown(
                        id="dd-season",
                        options=[{"label": label, "value": label} for label in SEASONS],
                        value=list(SEASONS.keys())[0],
                        clearable=False,
                        style={"width": "140px", "color": "black"},
                    ),
                ]),
                html.Div([
                    html.Label("Match", style={"color": "#aaa", "fontSize": "11px", "display": "block"}),
                    dcc.Dropdown(
                        id="dd-match",
                        placeholder="Select a match from database",
                        style={"width": "330px", "color": "black"},
                    ),
                ]),
                html.Div([
                    html.Label("Player", style={"color": "#aaa", "fontSize": "11px", "display": "block"}),
                    dcc.Dropdown(
                        id="dd-player",
                        placeholder="All players",
                        style={"width": "220px", "color": "black"},
                    ),
                ]),
                html.Div(
                    id="match-count",
                    style={
                        "color": "#aaa",
                        "fontSize": "12px",
                        "padding": "6px 10px",
                        "backgroundColor": DARK,
                        "borderRadius": "6px",
                        "border": "1px solid #333",
                        "whiteSpace": "nowrap",
                    },
                ),
            ],
        ),
        dcc.Tabs(
            id="tabs",
            value="shots",
            style={"backgroundColor": CARD},
            colors={"border": ACCENT, "primary": ACCENT, "background": CARD},
            children=[
                dcc.Tab(label="🎯 xG Shot Map", value="shots", style={"color": "white"}, selected_style={"color": ACCENT, "backgroundColor": DARK}),
                dcc.Tab(label="🔥 Zone Touch Map", value="heatmap", style={"color": "white"}, selected_style={"color": ACCENT, "backgroundColor": DARK}),
                dcc.Tab(label="📊 Player Stats", value="stats", style={"color": "white"}, selected_style={"color": ACCENT, "backgroundColor": DARK}),
                dcc.Tab(label="📅 Match Timeline", value="timeline", style={"color": "white"}, selected_style={"color": ACCENT, "backgroundColor": DARK}),
                dcc.Tab(label="➡️ Progressive Pass Map", value="buildup", style={"color": "white"}, selected_style={"color": ACCENT, "backgroundColor": DARK}),
            ],
        ),
        html.Div(id="tab-content", style={"padding": "20px 40px", "minHeight": "400px"}),
        html.Div(
            style={
                "padding": "10px 40px",
                "backgroundColor": CARD,
                "borderTop": "1px solid #333",
                "display": "flex",
                "alignItems": "center",
                "gap": "15px",
                "flexWrap": "wrap",
            },
            children=[
                html.Button(
                    "🔄 Fetch Data",
                    id="btn-scrape",
                    n_clicks=0,
                    style={
                        "backgroundColor": ACCENT,
                        "color": "white",
                        "border": "none",
                        "padding": "9px 20px",
                        "borderRadius": "6px",
                        "cursor": "pointer",
                        "fontSize": "13px",
                    },
                ),
                html.Button(
                    "↻ Refresh Matches",
                    id="btn-refresh-matches",
                    n_clicks=0,
                    style={
                        "backgroundColor": "#2b2b40",
                        "color": "white",
                        "border": "1px solid #444",
                        "padding": "9px 20px",
                        "borderRadius": "6px",
                        "cursor": "pointer",
                        "fontSize": "13px",
                    },
                ),
                html.Span(id="scrape-status", style={"color": "#aaa", "fontSize": "13px"}),
            ],
        ),
        dcc.Store(id="store-matches"),
        dcc.Store(id="store-events"),
        dcc.Store(id="store-stats"),
    ],
)


@callback(
    Output("store-matches", "data"),
    Output("dd-match", "options"),
    Output("dd-match", "value"),
    Output("match-count", "children"),
    Input("dd-team", "value"),
    Input("dd-season", "value"),
    Input("btn-refresh-matches", "n_clicks"),
)
def cb_load_matches(team_name, season_label, _refresh_clicks):
    team_id = PREMIER_LEAGUE_TEAMS[team_name]["id"]
    season_id = SEASONS[season_label]

    matches = api_get("/matches", {"team_id": team_id, "season_id": season_id})

    options = []
    for match in matches:
        home_name = match.get("home_team_name") or str(match.get("home_team_id", "?"))
        away_name = match.get("away_team_name") or str(match.get("away_team_id", "?"))
        score = f"{match.get('home_score', '?')}-{match.get('away_score', '?')}"
        label = f"{match.get('date', '?')} | {home_name} vs {away_name} ({score})"
        options.append({"label": label, "value": match["id"]})

    count_text = f"📁 {len(matches)} matches available in DB"
    return matches, options, None, count_text


@callback(
    Output("store-events", "data"),
    Input("dd-match", "value"),
)
def cb_load_events(match_id):
    if not match_id:
        return []
    return api_get(f"/events/{match_id}")


@callback(
    Output("store-stats", "data"),
    Input("dd-team", "value"),
    Input("dd-season", "value"),
)
def cb_load_stats(team_name, season_label):
    team_id = PREMIER_LEAGUE_TEAMS[team_name]["id"]
    season_id = SEASONS[season_label]
    stats = api_get(f"/stats/{team_id}/{season_id}")
    return stats if stats else []


@callback(
    Output("dd-player", "options"),
    Output("dd-player", "value"),
    Input("store-events", "data"),
    Input("dd-team", "value"),
)
def cb_players(events_data, team_name):
    team_id = PREMIER_LEAGUE_TEAMS[team_name]["id"]
    player_map = build_player_map(team_id)

    if events_data:
        df = normalize_events_df(events_data)
        if not df.empty:
            ids = (
                df[df["team_id"] == team_id]["player_id"]
                .dropna()
                .astype(int)
                .unique()
                .tolist()
            )
            options = sorted(
                [{"label": player_map.get(pid, f"#{pid}"), "value": pid} for pid in ids],
                key=lambda x: x["label"]
            )
            return options, None

    options = sorted(
        [{"label": name, "value": pid} for pid, name in player_map.items()],
        key=lambda x: x["label"]
    )
    return options, None


@callback(
    Output("scrape-status", "children"),
    Input("btn-scrape", "n_clicks"),
    State("dd-team", "value"),
    State("dd-season", "value"),
    prevent_initial_call=True,
)
def cb_scrape(n_clicks, team_name, season_label):
    if not n_clicks:
        return no_update

    result = api_post(
        "/scrape/team",
        {"team_name": team_name, "season_label": season_label}
    )

    if isinstance(result, Exception):
        return f"❌ {result}"

    if getattr(result, "status_code", None) == 202:
        return f"✅ Started scraping {team_name} {season_label}. Click 'Refresh Matches' after it finishes."

    return f"❌ {getattr(result, 'text', 'Unexpected error')}"


def render_shots(events_data, team_id, match_id, player_id):
    if not match_id:
        return no_data("Select a match to display the xG shot map")

    df = normalize_events_df(events_data)
    if df.empty:
        return no_data("No events found for this match")

    df = df[df["team_id"] == team_id].copy()
    if player_id:
        df = df[df["player_id"] == int(player_id)]

    shots = df[df["is_shot"]].dropna(subset=["x", "y"]).copy()
    if shots.empty:
        return no_data("No shots found for this selection")

    player_map = build_player_map(team_id)
    shots["xg"] = shots.apply(estimate_xg, axis=1)
    shots["player_name"] = shots["player_id"].map(player_map).fillna("Unknown")

    total_xg = round(shots["xg"].sum(), 2)
    total_goals = int(shots["is_goal"].sum())

    fig = base_pitch_fig(
        f"xG Shot Map | Match {match_id} | Goals: {total_goals} | xG: {total_xg}"
    )

    for is_goal, label, color in [
        (True, "Goal", ACCENT),
        (False, "Shot", "#f4d03f"),
    ]:
        subset = shots[shots["is_goal"] == is_goal]
        if subset.empty:
            continue

        fig.add_trace(go.Scatter(
            x=subset["x"],
            y=subset["y"],
            mode="markers",
            name=label,
            marker=dict(
                color=color,
                size=np.clip(subset["xg"] * 40, 8, 30),
                opacity=0.85,
                line=dict(color="white", width=1),
            ),
            customdata=np.stack([
                subset["minute"].fillna(0),
                subset["xg"].fillna(0),
                subset["player_name"],
            ], axis=-1),
            hovertemplate=(
                "<b>%{customdata[2]}</b><br>"
                "Minute: %{customdata[0]}<br>"
                "xG: %{customdata[1]:.2f}<br>"
                "Result: %{text}<extra></extra>"
            ),
            text=[label] * len(subset),
        ))

    return dcc.Graph(figure=fig)


def render_heatmap(events_data, team_id, match_id, player_id):
    if not match_id:
        return no_data("Select a match to display the zone touch map")

    df = normalize_events_df(events_data)
    if df.empty:
        return no_data("No events found for this match")

    df = df[df["team_id"] == team_id].copy()
    if player_id:
        df = df[df["player_id"] == int(player_id)]

    touches = df[df["is_touch"]].dropna(subset=["x", "y"]).copy()
    if touches.empty:
        return no_data("No touch coordinates found for this selection")

    x_bins = np.linspace(0, 100, 7)
    y_bins = np.linspace(0, 100, 6)

    heat, x_edges, y_edges = np.histogram2d(
        touches["x"], touches["y"], bins=[x_bins, y_bins]
    )

    fig = base_pitch_fig(f"Zone Touch Map | Match {match_id}")
    fig.add_trace(go.Heatmap(
        z=heat.T,
        x=(x_edges[:-1] + x_edges[1:]) / 2,
        y=(y_edges[:-1] + y_edges[1:]) / 2,
        colorscale="YlOrRd",
        opacity=0.65,
        showscale=True,
        hovertemplate="Touches: %{z}<extra></extra>",
    ))

    return dcc.Graph(figure=fig)


def render_stats(events_data, stats_data, team_id, team_name, match_id, player_id):
    player_map = build_player_map(team_id)

    if match_id:
        scope = f"Match {match_id}"
        df = normalize_events_df(events_data)
        if df.empty:
            return no_data("No events found for this match")

        stats_df = build_match_stats_from_events(df, team_id)

        if player_id:
            stats_df = stats_df[stats_df["player_id"] == int(player_id)]

    else:
        scope = "Full Season"
        stats_df = normalize_stats_df(stats_data)

        if not stats_df.empty and player_id:
            stats_df = stats_df[stats_df["player_id"] == int(player_id)]

    if stats_df.empty:
        return no_data(f"No stats found for {team_name}")

    stats_df["player_id"] = pd.to_numeric(stats_df["player_id"], errors="coerce")
    stats_df = stats_df.dropna(subset=["player_id"])
    stats_df["player_id"] = stats_df["player_id"].astype(int)

    for col in ["goals", "shots", "passes", "tackles", "touches"]:
        if col not in stats_df.columns:
            stats_df[col] = 0

    stats_df["shot_accuracy"] = (
        stats_df["goals"] / stats_df["shots"].replace(0, np.nan) * 100
    ).round(1).fillna(0)

    stats_df["name"] = stats_df["player_id"].map(player_map).fillna("Unknown")

    desired_cols = ["name", "goals", "shots", "shot_accuracy", "passes", "tackles", "touches"]
    stats_df = stats_df[desired_cols].copy()

    stats_df = stats_df.sort_values(
        by=["goals", "shots", "passes", "touches"],
        ascending=False
    ).reset_index(drop=True)

    total_goals = int(stats_df["goals"].sum()) if "goals" in stats_df.columns else 0
    total_shots = int(stats_df["shots"].sum()) if "shots" in stats_df.columns else 0

    return html.Div([
        html.H4(
            f"📊 Player Stats — {team_name} — {scope}",
            style={"color": "white", "marginBottom": "8px", "fontSize": "15px"},
        ),
        html.Div(
            f"Team totals: {total_goals} goals | {total_shots} shots",
            style={"color": "#bbb", "marginBottom": "12px", "fontSize": "13px"},
        ),
        dash_table.DataTable(
            data=stats_df.to_dict("records"),
            columns=[{"name": col.replace("_", " ").title(), "id": col} for col in stats_df.columns],
            sort_action="native",
            style_table={"overflowX": "auto"},
            style_header={
                "backgroundColor": CARD,
                "color": "white",
                "fontWeight": "bold",
                "fontSize": "13px",
            },
            style_cell={
                "backgroundColor": DARK,
                "color": "white",
                "textAlign": "center",
                "padding": "8px",
                "fontSize": "13px",
            },
            style_data_conditional=[
                {
                    "if": {"filter_query": "{goals} > 0"},
                    "color": ACCENT,
                    "fontWeight": "bold",
                },
                {
                    "if": {"column_id": "name"},
                    "textAlign": "left",
                },
            ],
            page_size=25,
        ),
    ])


def render_timeline(events_data, team_id, match_id):
    if not match_id:
        return no_data("Select a match to display the timeline")

    df = normalize_events_df(events_data)
    if df.empty:
        return no_data("No events found for this match")

    key_types = ["Goal", "Shot", "Card", "Tackle", "Save", "Pass"]
    color_map = {
        "Goal": ACCENT,
        "Shot": "#f4d03f",
        "Card": "#ff6b35",
        "Tackle": "#4ecdc4",
        "Save": "#45b7d1",
        "Pass": "#96ceb4",
    }

    df_key = df[df["type_display_name"].isin(key_types)].copy()
    if df_key.empty:
        return no_data("No key events found for this match")

    df_key["side"] = df_key["team_id"].apply(lambda t: 1 if t == team_id else -1)

    fig = go.Figure()

    for event_type in key_types:
        subset = df_key[df_key["type_display_name"] == event_type]
        if subset.empty:
            continue

        fig.add_trace(go.Scatter(
            x=subset["minute"],
            y=subset["side"],
            mode="markers",
            name=event_type,
            marker=dict(
                color=color_map.get(event_type, "white"),
                size=11,
                line=dict(color="white", width=0.5),
            ),
            hovertemplate="<b>%{text}</b> | Min: %{x}<extra></extra>",
            text=[event_type] * len(subset),
        ))

    fig.add_hline(y=0, line_dash="dash", line_color="#555")
    fig.update_layout(
        title=f"Match Events Timeline | Match {match_id}",
        xaxis_title="Minute",
        yaxis=dict(
            tickvals=[1, -1],
            ticktext=["Selected Team", "Opponent"],
            range=[-1.5, 1.5],
        ),
        plot_bgcolor=CARD,
        paper_bgcolor=DARK,
        font_color="white",
        height=380,
        legend=dict(bgcolor=CARD, bordercolor="#444", borderwidth=1),
        margin=dict(l=10, r=10, t=40, b=40),
    )

    return dcc.Graph(figure=fig)


def render_buildup(events_data, team_id, match_id, player_id):
    if not match_id:
        return no_data("Select a match to display build-up actions")

    df = normalize_events_df(events_data)
    if df.empty:
        return no_data("No events found for this match")

    df = df[df["team_id"] == team_id].copy()
    if player_id:
        df = df[df["player_id"] == int(player_id)]

    passes = df[df["type_display_name"] == "Pass"].dropna(subset=["x", "y", "end_x", "end_y"]).copy()
    if passes.empty:
        return no_data("No passes found for this selection")

    passes = passes[passes.apply(is_progressive_pass, axis=1)]
    if passes.empty:
        return no_data("No progressive passes found")

    fig = base_pitch_fig(f"Progressive Pass Map | Match {match_id}")

    for _, row in passes.iterrows():
        fig.add_annotation(
            x=row["end_x"],
            y=row["end_y"],
            ax=row["x"],
            ay=row["y"],
            xref="x",
            yref="y",
            axref="x",
            ayref="y",
            showarrow=True,
            arrowhead=2,
            arrowsize=1,
            arrowwidth=1.5,
            arrowcolor="#4ecdc4",
            opacity=0.75,
        )

    return dcc.Graph(figure=fig)


@callback(
    Output("tab-content", "children"),
    Input("tabs", "value"),
    Input("store-events", "data"),
    Input("store-stats", "data"),
    Input("dd-team", "value"),
    Input("dd-match", "value"),
    Input("dd-player", "value"),
)
def cb_render_tab(tab, events_data, stats_data, team_name, match_id, player_id):
    team_id = PREMIER_LEAGUE_TEAMS[team_name]["id"]

    if tab == "shots":
        return render_shots(events_data, team_id, match_id, player_id)

    if tab == "heatmap":
        return render_heatmap(events_data, team_id, match_id, player_id)

    if tab == "stats":
        return render_stats(events_data, stats_data, team_id, team_name, match_id, player_id)

    if tab == "timeline":
        return render_timeline(events_data, team_id, match_id)

    if tab == "buildup":
        return render_buildup(events_data, team_id, match_id, player_id)

    return html.Div()


if __name__ == "__main__":
    app.run(debug=False, host="0.0.0.0", port=8050)
