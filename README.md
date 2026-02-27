# Tycho Launch – Agentic Drug Launch Platform (Stage 1 MVP)

**Phase 1: Market Analytics** – Ontology + database schema + ClinicalTrials.gov ingestion pipeline + Asset Market Intelligence stub reports.

---

## Quickstart

### Prerequisites
- Python 3.12+
- [Poetry](https://python-poetry.org/docs/#installation)
- Docker + Docker Compose (for Postgres)

### 1. Install dependencies

```bash
poetry install
```

### 2. Configure environment

```bash
cp .env.example .env
# Edit .env if your Postgres settings differ from the defaults
```

Default connection string: `postgresql://tycho:tycho@localhost:5432/tycho_launch`

### 3. Start the database

```bash
# Option A – via CLI helper
poetry run tycho-launch db up

# Option B – directly
docker compose up -d
```

### 4. Apply database migrations

```bash
poetry run tycho-launch db migrate
```

### 5. Ingest clinical trials

```bash
poetry run tycho-launch ingest clinicaltrials --query "psoriasis" --limit 5
```

Sample output:
```
Ingesting ClinicalTrials.gov: query='psoriasis', limit=5
✓ Ingestion complete.
  Run ID       : <uuid>
  Status       : completed
  Fetched      : 5
  Created      : 5
  Updated      : 0
  Errors       : 0
```

### 6. Generate an Asset Market Intelligence report

```bash
poetry run tycho-launch report asset --asset "adalimumab"
```

Output is printed to stdout **and** written to `./out/adalimumab_report.json`.

---

## Running Tests

```bash
poetry run pytest -v
```

Tests use an in-memory SQLite database and mock HTTP calls — no network or Postgres required.

---

## Linting & Formatting

```bash
poetry run ruff check src/ tests/
poetry run ruff format src/ tests/
```

---

## Project Structure

```
/
├── pyproject.toml                    # Poetry + tool config
├── docker-compose.yml                # Postgres service
├── alembic.ini                       # Alembic root config
├── .env.example                      # Environment variable template
├── src/tycho_launch/
│   ├── config.py                     # Settings (DATABASE_URL etc.)
│   ├── cli.py                        # Typer CLI entrypoint
│   ├── db/
│   │   ├── engine.py                 # SQLAlchemy engine & session
│   │   ├── models.py                 # ORM models (all entities)
│   │   └── migrations/               # Alembic migrations
│   │       └── versions/
│   │           └── a1b2c3d4e5f6_initial.py
│   ├── ontology/
│   │   ├── schema.md                 # Entity definitions & relationships
│   │   └── confidence.py             # Confidence scoring logic
│   ├── ingest/
│   │   ├── base.py                   # Abstract BaseIngester
│   │   └── clinicaltrials_gov.py     # ClinicalTrials.gov v2 pipeline
│   ├── transform/
│   │   └── normalize.py              # Data normalization helpers
│   └── reporting/
│       └── asset_report.py           # Asset Market Intelligence report
└── tests/
    ├── conftest.py                   # Shared fixtures (in-memory SQLite)
    ├── test_smoke_cli.py             # CLI help / command registration tests
    └── test_ingest_clinicaltrials.py # Ingestion + idempotency + report tests
```

---

## CLI Reference

| Command | Description |
|---------|-------------|
| `tycho-launch db up` | Start Postgres via `docker compose up -d` |
| `tycho-launch db migrate` | Apply Alembic migrations (`upgrade head`) |
| `tycho-launch ingest clinicaltrials --query TEXT --limit N` | Ingest from ClinicalTrials.gov |
| `tycho-launch report asset --asset TEXT` | Generate JSON report for an asset |

---

## Stage 1 Limitations

This is an MVP. The following are explicitly **out of scope** for Stage 1:

| Limitation | Notes |
|-----------|-------|
| **CMS / prescription volume** | Not ingested; noted in confidence report |
| **FDA approval data** | Not ingested |
| **Epidemiology / patient counts** | Not ingested |
| **Pricing & reimbursement** | Not ingested |
| **Multi-TA coverage** | Only trials matching the query are stored |
| **Asset entity curation** | Assets are derived heuristically from `interventions` text |
| **UI frontend** | CLI only |
| **Proprietary data sources** | ClinicalTrials.gov public API only |
| **Payer negotiation agents** | Not implemented |
| **Reinforcement learning** | Not implemented |
| **Confidence score > 0.5** | Stage 1 cap; proprietary data required for higher scores |

---

## Ontology

See [`src/tycho_launch/ontology/schema.md`](src/tycho_launch/ontology/schema.md) for the full entity model, relationship diagram, and confidence scoring formula.
