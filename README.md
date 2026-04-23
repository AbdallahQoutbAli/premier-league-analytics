# ⚽ Premier League Analytics

End-to-end data platform for Premier League match analytics using WhoScored data.
Includes data ingestion, transformation, orchestration, API layer, and interactive dashboard.

---

## 🏗️ Architecture

```
User Browser
    │
    ▼
Plotly Dash (port 8050)
    │
    ▼
FastAPI (port 8000)
    │
    ▼
Supabase (Postgres)
    ▲
    │
Dagster (port 3000)
    │  orchestrates
    ├── Data Ingestion (Scraper)
    ├── Data Transformation (xG, stats, features)
    └── Scheduled Pipelines
    │
    ▼
WhoScored.com
```

---

## 🚀 Tech Stack

* **Python 3.12**
* **FastAPI** — backend API
* **Plotly Dash** — interactive dashboard
* **Supabase (Postgres)** — database
* **Dagster** — data orchestration
* **Selenium** — web scraping
* **Docker** — containerisation

---

## ⚙️ Setup

### 1. Database

Run:

```sql
schema.sql
```

in your Supabase SQL Editor.

---

### 2. Environment

```bash
cp .env.example .env
```

Fill in:

* `SUPABASE_URL`
* `SUPABASE_KEY`
* `API_BASE_URL`

---

### 3. Run with Docker

```bash
docker compose up --build
```

---

## 🌐 Access

| Service    | URL                        |
| ---------- | -------------------------- |
| Dashboard  | http://localhost:8050      |
| API Docs   | http://localhost:8000/docs |
| Dagster UI | http://localhost:3000      |

---

## 📊 Features

### Dashboard Tabs

* 🎯 **Shot Map** — shots with goals highlighted
* 🔥 **Touch Heatmap** — player activity density
* 📊 **Player Stats** — aggregated performance metrics
* 📈 **xG Flow** — match momentum over time
* ➡️ **Build-Up Map** — progressive + key passes

---

## 🔁 Data Orchestration (Dagster)

Dagster is used as the orchestration layer to separate ingestion, transformation, and serving.

### Pipelines

#### 1. `ingest_team_season`

* Fetch matches for a team & season
* Detect missing matches
* Scrape and load data

#### 2. `build_analytics`

* Compute player statistics
* Generate xG features
* Build progressive pass datasets

#### 3. `daily_refresh`

* Runs ingestion + analytics
* Scheduled daily

---

## 🧱 Data Layers

### Raw Layer

* `matches`
* `players`
* `match_events`

### Analytics Layer (Materialized)

* `analytics_player_season_stats`
* `analytics_match_stats`
* `analytics_shot_features`
* `analytics_pass_features`

---

## 🔌 API Endpoints

| Method | Endpoint                       | Description             |
| ------ | ------------------------------ | ----------------------- |
| GET    | `/teams`                       | All teams               |
| GET    | `/seasons`                     | Available seasons       |
| POST   | `/scrape/team`                 | Scrape full team season |
| POST   | `/scrape/match`                | Scrape single match     |
| GET    | `/matches`                     | Filter matches          |
| GET    | `/players/{team_id}`           | Team players            |
| GET    | `/stats/{team_id}/{season_id}` | Season stats            |
| GET    | `/events/{match_id}`           | Match events            |

---

## 📁 Project Structure

```
premier-analytics/
├── schema.sql
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
│
├── src/
│   ├── api.py
│   ├── dashboard.py
│   ├── db.py
│   ├── scraper.py
│   ├── models.py
│   └── teams.py
│
├── dagster_project/
│   ├── assets/
│   │   ├── ingestion.py
│   │   ├── transforms.py
│   │   └── analytics.py
│   ├── jobs.py
│   ├── schedules.py
│   └── definitions.py
```

---

## 🧠 Design Decisions

* Separation of concerns between ingestion, transformation, and serving
* Precomputed analytics tables (not computed on request)
* Modular pipeline design using Dagster assets
* Scalable architecture aligned with modern data platforms

---

## 📈 Future Improvements

* Partitioned pipelines (by match_id or season)
* Snowflake / BigQuery warehouse integration
* Real-time streaming ingestion
* Advanced metrics (xT, possession chains, carries)
* CI/CD for pipelines

---

## 💬 Interview Talking Points

* Introduced Dagster to orchestrate pipelines and improve reliability
* Built derived datasets (xG, player stats, build-up features)
* Separated raw vs analytics layers
* Optimised performance by precomputing metrics
* Designed system similar to modern data platforms (lakehouse style)

---

## 👤 Author

**Abdallah Qoutb**
Data Engineer — NHS / Analytics / Data Platforms
