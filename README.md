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
cmake --build build   # also builds the learner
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

## Predictions and learning

```bash
.venv/bin/python ml/train.py       # baseline tables and gradient-boosted model
.venv/bin/python ml/train_dnn.py   # deep network; add --no-feedback to ignore reports
```

Download `data/hourly/hourly.parquet` from the Hugging Face dataset
`digitalhen/us-airport-wait-times` (CC BY 4.0) to `data/hourly.parquet` first.
Restart Django after retraining.

| Piece | Where | When it updates |
|---|---|---|
| Deep network (future-date quantiles) | `backend/predictions/dnn.py` | when you run `train_dnn.py` |
| Collaborative filtering and bandit | `recsys/src/learner.cpp` | on the next plan after new feedback |

Feedback: `GET /api/trips/?user_id=`, `POST /api/feedback/` (only after departure).
Tests: `.venv/bin/python backend/manage.py test recommendations` (run `ml/train.py` first).

## Data in Neon

Excel rows, wait history, model files and scores, the tip catalog, trips and
feedback are all stored in Neon. Training reads the history from Neon and falls
back to the local file. After retraining, upload the new model files with
`.venv/bin/python backend/manage.py sync_neon`. The app loads models from
`ml/models/`; the database copies are backups.

## Limits

- Less than a year of data, so seasonal and far-future predictions are weak.
- Feedback is anonymous and unverified. Add rate limits and accounts before deploying publicly.
