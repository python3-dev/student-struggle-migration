# CMS Backend

## Technology Stack
- **Runtime:** Python 3.12+
- **Framework:** FastAPI + Granian (RSGI/Rust)
- **Database:** PostgreSQL 18.1 (Async via asyncpg + SQLModel)
- **Tooling:** uv, ruff, mypy

## Setup
1. Install uv: `curl -LsSf https://astral.sh/uv/install.sh | sh`
2. Sync dependencies: `uv sync`
3. Start DB: `docker compose up -d`
4. Run App: `uv run granian --interface rsgi src.app.main:app --reload`
