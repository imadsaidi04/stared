# Airport security helper

A web app that helps flyers prepare for airport security.

## Architecture

```
 React (frontend/)            Django REST (backend/)            C++ (recsys/)
 Vite + TypeScript  ──/api──▶  reference/   Excel rows API       recsys_core
                              recommendations/  POST recs ──▶   (pybind11 module,
                                                                 imported by Django)
                                     │
                                     ▼
                           Neon Postgres (DATABASE_URL in .env)
```

| Part | Folder | Role |
|---|---|---|
| UI | `frontend/` | React screen; calls `/api` (Vite proxies to Django on :8000) |
| API | `backend/` | Django + DRF; owns the database and calls the recommender |
| Reference data | `backend/reference/` | `ExcelRow` table loaded from `Method_TSA_Tables.xlsx` |
| Recommender | `backend/recommendations/` | Thin Python wrapper in `services.py` |
| Recommender core | `recsys/` | C++ scoring (`src/recommender.cpp`), pybind11 binding (`src/bindings.cpp`) |
| Database | Neon | PostgreSQL 18, connection string in the root `.env` |

The Python side only ever calls `recsys_core.recommend(catalog, trip_tags, top_k)`.
The scoring in C++ is a placeholder (tag overlap); replace the body in
`recsys/src/recommender.cpp` without changing the signature.

## Setup

Requires Python 3.12, Node 20+, CMake, and Xcode command-line tools.

```bash
# 1. Python env and dependencies
python3.12 -m venv .venv
.venv/bin/pip install -r requirements.txt

# 2. Environment: copy and fill in
cp .env.example .env          # set DATABASE_URL to your Neon connection string

# 3. Build the C++ recommender into backend/recommendations/
cd recsys
cmake -S . -B build -DPython_EXECUTABLE="$(cd .. && pwd)/.venv/bin/python" \
      -Dpybind11_DIR="$(../.venv/bin/python -m pybind11 --cmakedir)" \
      -DCMAKE_BUILD_TYPE=Release
cmake --build build
cd ..

# 4. Database: create tables and load the Excel workbook
.venv/bin/python backend/manage.py migrate
.venv/bin/python backend/manage.py load_excel

# 5. Run
.venv/bin/python backend/manage.py runserver     # API on :8000
cd frontend && npm install && npm run dev         # UI on :5173
```

## API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/reference/rows/` | All Excel rows; add `?sheet=Table3` to filter |
| POST | `/api/recommendations/` | Body `{"trip_tags": [...], "top_k": 5}` returns ranked items |

## Not built yet

- Real airport wait-time data and the ML model (the workbook is transportation
  methodology data, not wait times).
- A database table for the item catalog (currently hard-coded in
  `backend/recommendations/services.py`).
- Auth, deployment, and tests beyond the smoke checks.
