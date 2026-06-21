# CineMatch API

CineMatch API is a backend-only movie discovery and recommendation system built with Django REST Framework.

The project is being developed incrementally and will include movie ingestion, semantic search, user preferences, and personalized recommendations.

> **Status:** Phase 0 - project foundation.

## Stack

- Python 3.12, Django, and Django REST Framework
- PostgreSQL with pgvector
- Redis and Celery
- Docker Compose
- Pytest, Ruff, and mypy

## Getting Started

Requirements: Docker and Docker Compose.

```powershell
docker compose up --build
```

The Django admin is available at `http://127.0.0.1:8000/admin/`.

```powershell
docker compose down
```

To run the development tools locally:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements-dev.lock
```

## Quality checks

```powershell
ruff format --check .
ruff check .
mypy config tests manage.py
pytest
python manage.py check
```
