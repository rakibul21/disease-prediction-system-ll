# Disease Prediction Management System

A web app where a user registers, logs in, selects symptoms, and gets the most likely
diseases (top 3 with a match score), precautions and the specialist to consult.
Built as **microservices** with Flask and a pure-Python Naive Bayes model (no scikit-learn needed).

> Educational project. The model is trained on a small **synthetic dataset** generated from
> symptom profiles in `prediction-service/data.py`. It is **not** a medical diagnosis tool.

**Course:** Software Design, Dongshin University
**Professor:** Musa Ibrahim

| Team member | Student ID |
| --- | --- |
| Hasan MD Rakibul | 2677526 |
| Hosen Aiyub | 2677530 |
| Islam MD Din | 2677519 |

## Features
- User registration / login / logout (passwords hashed)
- Symptom picker with live search
- ML prediction: top 3 diseases + match score, precautions, doctor type
- Prediction history per user (view / delete), print or save result as PDF
- About page and footer showing course, professor and team
- Disease library page (19 diseases, 38 symptoms)
- Admin dashboard: user list, total predictions, most predicted diseases, model accuracy

## Architecture: two services and one database

The browser talks only to the **web service**. The web service calls the **prediction service** over HTTP (REST, JSON) and owns the database.

| Service | Port | Job | Own data |
| --- | --- | --- | --- |
| `web-service` | 5000 | Web pages, login session, user accounts, prediction history, admin dashboard | PostgreSQL database (`users` and `predictions` tables) |
| `prediction-service` | 5002 | Knowledge base and Naive Bayes model | none (stateless) |

```
 Browser --> web-service --> prediction-service   (no database)
                 |
                 +--> PostgreSQL database
```

- **The model is its own service.** It can be changed, scaled or restarted without touching the web app, and only the web service uses the database.
- **Only the web service is public.** The prediction service accepts calls only with the shared `X-Internal-Key` header.
- **Failures stay small.** If the prediction service is down, the home page, login, history and About page still work, and the web service shows a clear 503 message for the pages that need it.
- **Health checks.** Both services have `/health`. The web service also has `/ready`, which shows whether the database and the prediction service are up.

### REST API of the prediction service (called by the web service)

`GET /symptoms`, `GET /diseases`, `GET /diseases/<name>`, `POST /predict`, `GET /model`, `GET /health`

## Run locally (no Docker)

Requires Python 3.9+.

```bash
python -m venv venv
# Windows:  venv\Scripts\activate
# Mac/Linux: source venv/bin/activate

pip install -r requirements.txt
python run_local.py
```

`run_local.py` starts the two services (each its own process) and prints their ports. Open http://127.0.0.1:5000 and press `Ctrl+C` to stop. The web service creates its own SQLite file (`web-service/web.db`).

### Demo admin account
- Email: `admin@example.com`
- Password: `admin123`

## Run with Docker (two containers + PostgreSQL)

```bash
docker compose up --build
```

Open http://localhost:5000 and check http://localhost:5000/ready. Only the web service is published; the prediction service and the database stay on a private network. Stop with `docker compose down` (add `-v` to delete the data).

Check the running system from the command line:

```bash
python scripts/smoke_test.py http://localhost:5000
```

## Cloud-native features

| Feature | How it is done here |
| --- | --- |
| Containerised | One `Dockerfile` per service (Python 3.12 slim, non-root user, `HEALTHCHECK`) |
| Production server | `gunicorn` with `gunicorn.conf.py` in every service |
| External database | PostgreSQL through `DATABASE_URL` (SQLite only if it is not set) |
| Config from the environment | `SECRET_KEY`, `INTERNAL_API_KEY`, `DATABASE_URL`, `ADMIN_EMAIL`, `ADMIN_PASSWORD`, `PREDICTION_URL`, `PORT`, `LOG_LEVEL` (see `.env.example`) |
| Stateless services | The web service keeps the login in a signed cookie and its data in PostgreSQL; the prediction service has no data |
| Logs to stdout | Collected by Docker or the platform |
| CI/CD | `.github/workflows/ci.yml` runs the tests on SQLite and PostgreSQL, then builds both images and smoke-tests the whole system |
| Blueprint for Render.com | `render.yaml` in the repository root, for the free plan (not tested on Render yet) |

## Tests

```bash
python -m unittest discover -s tests -v
```

The 26 tests start the two real services as separate processes and use the system through HTTP. Test names match the test cases (TC-01 to TC-26) in the RTM. TC-25 checks that the services are independent (database only in the web service, internal key) and TC-26 checks that the system keeps working when a service is stopped.

Run them on PostgreSQL:

```bash
pip install psycopg2-binary
set TEST_PG_URL=postgresql://user:pass@localhost:5432      # Windows
export TEST_PG_URL=postgresql://user:pass@localhost:5432   # Mac/Linux
python -m unittest discover -s tests -v
```

## Project structure

```
web-service/          Web pages (templates, static), session, store.py (users and history), db.py, clients.py (calls the prediction service)
prediction-service/   data.py (knowledge base), model.py (Naive Bayes), app.py (API)
scripts/smoke_test.py End-to-end check of a running system
tests/                harness.py (starts the services) and test_integration.py
run_local.py          Starts all services without Docker
docker-compose.yml    All services + PostgreSQL
.env.example          Example environment variables
RACI-matrix.md        Team responsibilities
```

Each service folder is self-contained (own `requirements.txt`, `Dockerfile`, `gunicorn.conf.py`).

## Possible future improvements
- Train the model on a real dataset (for example from Kaggle)
- Nearby medical facility map, more diseases (Dengue and Diabetes first)
- Split the web service further (separate auth and history services) when the team grows; token-based login (JWT) between the services, CSRF protection, e-mail password reset
- Message queue for events, Kubernetes manifests, database migrations (Alembic)
