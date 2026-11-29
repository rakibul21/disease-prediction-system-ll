"""Data layer of the web service: user accounts and prediction history.

This service owns the database (PostgreSQL in the cloud, a SQLite file for a local run).
The prediction service never touches it. Every function opens its own short connection.
"""
import json
import os
from datetime import datetime

from werkzeug.security import check_password_hash, generate_password_hash

import db as database

SCHEMA_SQLITE = """
CREATE TABLE IF NOT EXISTS users(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    is_admin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS predictions(
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id INTEGER NOT NULL,
    symptoms TEXT NOT NULL,
    results TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""
SCHEMA_PG = """
CREATE TABLE IF NOT EXISTS users(
    id SERIAL PRIMARY KEY,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    is_admin INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS predictions(
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    symptoms TEXT NOT NULL,
    results TEXT NOT NULL,
    created_at TEXT NOT NULL
);
"""


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def init_db():
    conn = database.connect()
    try:
        database.init_schema(conn, SCHEMA_SQLITE, SCHEMA_PG, lock_id=727201)
        if not conn.execute("SELECT 1 FROM users WHERE is_admin=1").fetchone():
            conn.execute(
                "INSERT INTO users(name,email,password_hash,is_admin,created_at) "
                "VALUES(?,?,?,1,?) ON CONFLICT(email) DO NOTHING",
                ("Admin", os.environ.get("ADMIN_EMAIL", "admin@example.com"),
                 generate_password_hash(os.environ.get("ADMIN_PASSWORD", "admin123")), now()),
            )
            conn.commit()
    finally:
        conn.close()


def _run(fn):
    conn = database.connect()
    try:
        return fn(conn)
    finally:
        conn.close()


# ---------- users ----------
def register(name, email, password):
    """Return 201 (created), 400 (bad input) or 409 (email already registered)."""
    name, email = str(name).strip(), str(email).strip().lower()
    if not name or "@" not in email or len(str(password)) < 6:
        return 400

    def op(c):
        try:
            c.insert("INSERT INTO users(name,email,password_hash,created_at) VALUES(?,?,?,?)",
                     (name, email, generate_password_hash(str(password)), now()))
            c.commit()
            return 201
        except database.IntegrityError:
            c.rollback()
            return 409
    return _run(op)


def login(email, password):
    """Return {id, name, is_admin} or None."""
    row = _run(lambda c: c.execute(
        "SELECT * FROM users WHERE email=?", (str(email).strip().lower(),)).fetchone())
    if row and check_password_hash(row["password_hash"], str(password)):
        return {"id": row["id"], "name": row["name"], "is_admin": bool(row["is_admin"])}
    return None


def users():
    rows = _run(lambda c: c.execute(
        "SELECT id,name,email,is_admin,created_at FROM users ORDER BY id").fetchall())
    return [{"id": r["id"], "name": r["name"], "email": r["email"],
             "is_admin": bool(r["is_admin"]), "created_at": r["created_at"]} for r in rows]


# ---------- predictions ----------
def _as_dict(r):
    return {"id": r["id"], "user_id": r["user_id"], "symptoms": json.loads(r["symptoms"]),
            "results": json.loads(r["results"]), "created_at": r["created_at"]}


def save_prediction(user_id, symptoms, results):
    def op(c):
        new_id = c.insert("INSERT INTO predictions(user_id,symptoms,results,created_at) VALUES(?,?,?,?)",
                          (user_id, json.dumps(symptoms), json.dumps(results), now()))
        c.commit()
        return new_id
    return _run(op)


def history_of(user_id):
    rows = _run(lambda c: c.execute(
        "SELECT * FROM predictions WHERE user_id=? ORDER BY id DESC", (user_id,)).fetchall())
    return [_as_dict(r) for r in rows]


def prediction(pid):
    row = _run(lambda c: c.execute("SELECT * FROM predictions WHERE id=?", (pid,)).fetchone())
    return _as_dict(row) if row else None


def delete_prediction(pid, user_id):
    """Delete only the owner's record. Returns the number of deleted rows (0 or 1)."""
    def op(c):
        n = c.execute("DELETE FROM predictions WHERE id=? AND user_id=?", (pid, user_id)).rowcount
        c.commit()
        return n
    return _run(op)


def stats():
    def op(c):
        total = c.execute("SELECT COUNT(*) AS n FROM predictions").fetchone()["n"]
        per_user = {str(r["user_id"]): r["n"] for r in
                    c.execute("SELECT user_id, COUNT(*) AS n FROM predictions GROUP BY user_id")}
        counts = {}
        for r in c.execute("SELECT results FROM predictions"):
            top = json.loads(r["results"])[0][0]
            counts[top] = counts.get(top, 0) + 1
        return {"total": total, "per_user": per_user, "ranked": sorted(counts.items(), key=lambda x: -x[1])}
    return _run(op)
