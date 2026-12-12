"""A local shared ceiling for explicitly enrolled projects, in micro-USD."""

import sqlite3
import uuid
from contextlib import closing
from pathlib import Path


def initialize(path, cap, paid=0, held=0):
    if (any(type(x) is not int or x < 0 for x in (cap, paid, held))
            or cap < paid + held or cap >= 2**63):
        raise ValueError("invalid shared allowance")
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    # Exclusive creation prevents an accidental reset of settled and pending calls.
    path.touch(exist_ok=False, mode=0o600)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE allowance (id TEXT PRIMARY KEY, cap INTEGER, paid INTEGER, held INTEGER)")
        db.execute("INSERT INTO allowance VALUES (?,?,?,?)", (uuid.uuid4().hex, cap, paid, held))
        db.execute("""CREATE TABLE charges (project TEXT, name TEXT, request TEXT,
                    reserve INTEGER NOT NULL, cost INTEGER, PRIMARY KEY(project,name))""")
    return status(path)


def _totals(db, prefix):
    identity, cap, paid, held = db.execute(f"SELECT * FROM {prefix}allowance").fetchone()
    costs, pending = db.execute(
        f"SELECT SUM(cost),SUM(CASE WHEN cost IS NULL THEN reserve ELSE 0 END) FROM {prefix}charges"
    ).fetchone()
    paid += costs or 0
    held += pending or 0
    return {"id": identity, "cap": cap, "paid": paid, "held": held,
            "available": cap - paid - held}


def status(path):
    with closing(sqlite3.connect(Path(path).resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        return _totals(db, "")


def attach(db, pool):
    path = Path(pool["path"])
    if not path.is_file():
        raise ValueError("shared allowance unavailable")
    db.execute("ATTACH DATABASE ? AS pool", (str(path),))
    # Atomic commit across both files requires rollback journals, not WAL.
    for schema in ("main", "pool"):
        mode = db.execute(f"PRAGMA {schema}.journal_mode").fetchone()[0]
        if mode not in {"delete", "truncate", "persist"}:
            raise ValueError("shared funding requires on-disk rollback journals")
    db.execute("BEGIN IMMEDIATE")
    if _totals(db, "pool.")["id"] != pool["id"]:
        raise ValueError("shared allowance replaced")


def reserve(db, project, name, request, amount):
    from .journal import BudgetExhausted

    if amount > _totals(db, "pool.")["available"]:
        raise BudgetExhausted("shared allowance exhausted")
    db.execute("INSERT INTO pool.charges VALUES (?,?,?,?,NULL)", (project, name, request, amount))


def settle(db, project, name, request, amount):
    cur = db.execute("""UPDATE pool.charges SET cost=? WHERE project=? AND name=?
                      AND request=? AND cost IS NULL AND reserve>=?""",
                     (amount, project, name, request, amount))
    if cur.rowcount != 1:
        raise ValueError("shared reservation changed")
