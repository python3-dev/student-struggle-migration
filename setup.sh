#!/bin/bash

# ==============================================================================
# CMS Backend Project Setup Script
# Stack: Python 3.12+, FastAPI, Granian, SQLModel, PostgreSQL 18.1, uv
# ==============================================================================

# Exit immediately if a command exits with a non-zero status
set -e

PROJECT_NAME="cms_backend"

echo "🚀 Initializing Project: $PROJECT_NAME..."

# 1. Create Directory Structure
# ------------------------------------------------------------------------------
echo "📂 Creating directory structure..."

mkdir -p $PROJECT_NAME
cd $PROJECT_NAME

# Create Core Application Structure
mkdir -p src/app/core
mkdir -p src/app/modules/auth
mkdir -p src/app/modules/users
mkdir -p src/app/modules/posts
mkdir -p src/app/modules/media
mkdir -p src/app/modules/taxonomy
mkdir -p src/scripts

# Create Tests Directory
mkdir -p tests/api
mkdir -p tests/unit

# Create Migration Directory (Placeholder for Alembic)
mkdir -p alembic/versions

# 2. Create Python Package Markers (__init__.py)
# ------------------------------------------------------------------------------
# This ensures every folder is treated as a module by tools like mypy and pytest
echo "🐍 Creating __init__.py files..."
find src -type d -exec touch {}/__init__.py \;
find tests -type d -exec touch {}/__init__.py \;

# 3. Generate Configuration Files
# ------------------------------------------------------------------------------

# --- pyproject.toml (Dependency Management via uv) ---
echo "⚙️  Generating pyproject.toml..."
cat <<EOF > pyproject.toml
[project]
name = "cms-backend"
version = "0.1.0"
description = "High-performance CMS Backend using FastAPI, Granian, and PostgreSQL 18"
readme = "README.md"
requires-python = ">=3.12"
dependencies = [
    "fastapi[all]>=0.112.0",
    "granian>=1.5.0",           # Rust HTTP Server
    "sqlmodel>=0.0.21",         # ORM
    "asyncpg>=0.29.0",          # Async Driver
    "alembic>=1.13.0",          # Migrations
    "pydantic-settings>=2.4.0", # Configuration
    "orjson>=3.10.0",           # High-performance JSON
    "python-multipart>=0.0.9",  # Forms/File Uploads
    "passlib[bcrypt]>=1.7.4",   # Password Hashing
    "pyjwt>=2.9.0",             # JWT Tokens
    "uuid6>=2024.7.10"          # UUIDv7 Support
]

[tool.uv]
dev-dependencies = [
    "ruff>=0.5.0",              # Fast Linter
    "mypy>=1.11.0",             # Static Type Checker
    "pytest>=8.3.0",            # Testing
    "pytest-asyncio>=0.23.0",   # Async Testing
    "refurb>=2.0.0",            # Modern Python Refactoring
    "httpx>=0.27.0"             # Test Client
]

[tool.pytest.ini_options]
minversion = "6.0"
addopts = "-ra -q --asyncio-mode=auto"
testpaths = ["tests"]
pythonpath = ["src"]

[tool.mypy]
strict = true
plugins = ["pydantic.mypy"]
exclude = ["alembic"]

[tool.ruff]
line-length = 88
target-version = "py312"
exclude = ["alembic"]

[tool.ruff.lint]
# E/W: Pycodestyle, F: Pyflakes, I: Isort, B: Bugbear, 
# UP: Pyupgrade, N: Naming, S: Bandit (Security), ASYNC: Async rules
select = ["E", "W", "F", "I", "B", "UP", "N", "S", "ASYNC", "SIM", "TCH"]
ignore = []

[tool.ruff.lint.isort]
known-first-party = ["app"]
EOF

# --- ruff.toml (Explicit Linter Config - optional override) ---
echo "🧹 Generating ruff.toml..."
cat <<EOF > ruff.toml
# This file is optional if config is in pyproject.toml, 
# but good for IDEs that look for specific config files.
line-length = 88
EOF

# --- refurb.toml (Modernizer) ---
echo "✨ Generating refurb.toml..."
cat <<EOF > refurb.toml
[tool.refurb]
enable_all = true
EOF

# --- compose.yaml (Infrastructure) ---
echo "🐳 Generating compose.yaml..."
cat <<EOF > compose.yaml
services:
  db:
    image: postgres:18.1-alpine
    container_name: cms_db
    restart: always
    shm_size: 1g
    environment:
      POSTGRES_USER: cms_user
      POSTGRES_PASSWORD: secure_dev_password
      POSTGRES_DB: cms_db
    ports:
      - "5432:5432"
    volumes:
      - postgres_data:/var/lib/postgresql/data
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U cms_user -d cms_db"]
      interval: 5s
      timeout: 5s
      retries: 5

volumes:
  postgres_data:
EOF

# --- .gitignore ---
echo "🙈 Generating .gitignore..."
cat <<EOF > .gitignore
__pycache__/
*.py[cod]
*$py.class
.venv/
.env
.DS_Store
.coverage
htmlcov/
.pytest_cache/
.mypy_cache/
.ruff_cache/
*.db
*.sqlite3
postgres_data/
dist/
EOF

# --- .dockerignore ---
echo "🐳 Generating .dockerignore..."
cat <<EOF > .dockerignore
__pycache__
*.pyc
*.pyo
*.pyd
.Python
env
.venv
.git
.gitignore
tests
EOF

# --- README.md ---
echo "📖 Generating README.md..."
cat <<EOF > README.md
# CMS Backend

## Technology Stack
- **Runtime:** Python 3.12+
- **Framework:** FastAPI + Granian (RSGI/Rust)
- **Database:** PostgreSQL 18.1 (Async via asyncpg + SQLModel)
- **Tooling:** uv, ruff, mypy

## Setup
1. Install uv: \`curl -LsSf https://astral.sh/uv/install.sh | sh\`
2. Sync dependencies: \`uv sync\`
3. Start DB: \`docker compose up -d\`
4. Run App: \`uv run granian --interface rsgi src.app.main:app --reload\`
EOF

# 4. Final Instructions
# ------------------------------------------------------------------------------
echo ""
echo "✅ Project scaffolding complete!"
echo "--------------------------------------------------------"
echo "Next Steps:"
echo "1. cd $PROJECT_NAME"
echo "2. Ensure you have 'uv' installed."
echo "3. Run 'uv sync' to create the virtual environment."
echo "4. Run 'docker compose up -d' to start PostgreSQL 18.1."
echo "--------------------------------------------------------"