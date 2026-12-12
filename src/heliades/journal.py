"""Resumable project journal. No analysis, observation or model dependencies."""

import json
import math
import sqlite3
from contextlib import closing, contextmanager
from pathlib import Path

from . import funding
from .survey import digest


class BudgetExhausted(ValueError):
    """No new provider call fits in the remaining budget."""


class Journal:
    """One immutable design, ordered milestones and paid calls per project.

    A paid call is reserved before dispatch, so a killed caller cannot silently
    pay twice. A second coordinator can observe pending work but cannot own it.
    """

    def __init__(self, path, design):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.design = json.loads(json.dumps(design, allow_nan=False))
        cap = self.design.get("budget_micro_usd", 0)
        if type(cap) is not int or cap < 0:
            raise ValueError("invalid budget")
        self.cap = cap
        self.pool = self.design.get("funding")
        self.project = digest([str(self.path.resolve()), self.design])
        with self.transaction() as db:
            db.execute("""CREATE TABLE IF NOT EXISTS events
                (seq INTEGER PRIMARY KEY, name TEXT UNIQUE, body TEXT, seal TEXT)""")
            db.execute("""CREATE TABLE IF NOT EXISTS calls
                (name TEXT PRIMARY KEY, request TEXT, reserve INTEGER, cost INTEGER,
                response TEXT, seal TEXT)""")
            first = self._read(db)
            if not first:
                self._insert(db, [], "project", self.design)
            elif first[0]["body"] != self.design:
                raise ValueError("project changed, use a fresh journal")

    @contextmanager
    def transaction(self):
        with closing(sqlite3.connect(self.path, timeout=20)) as db, db:
            if self.pool:
                funding.attach(db, self.pool)
            else:
                db.execute("BEGIN IMMEDIATE")
            yield db

    def _read(self, db):
        history = []
        for seq, name, raw, seal in db.execute("SELECT * FROM events ORDER BY seq"):
            body = json.loads(raw)
            previous = history[-1]["seal"] if history else None
            if seq != len(history) or digest([seq, previous, name, body]) != seal:
                raise ValueError("event history changed")
            history.append({"name": name, "body": body, "seal": seal})
        return history

    def _insert(self, db, history, name, body):
        previous = history[-1]["seal"] if history else None
        seq = len(history)
        seal = digest([seq, previous, name, body])
        db.execute(
            "INSERT INTO events VALUES (?,?,?,?)",
            (seq, name, json.dumps(body, allow_nan=False), seal),
        )
        return seal

    def events(self):
        with self.transaction() as db:
            return self._read(db)

    def append(self, name, body, previous):
        """Compare-and-append with idempotent replay of identical steps."""
        with self.transaction() as db:
            events = self._read(db)
            for i, e in enumerate(events):
                if e["name"] == name:
                    if (
                        not i
                        or events[i - 1]["seal"] != previous
                        or digest(body) != digest(e["body"])
                    ):
                        raise ValueError("divergent replay")
                    return e["seal"]
            if not events or events[-1]["seal"] != previous:
                raise ValueError("stale checkpoint")
            return self._insert(db, events, name, body)

    def _receipts(self, db):
        rows = {}
        for name, req, reserve, cost, raw, seal in db.execute("SELECT * FROM calls"):
            if digest([name, req, reserve, cost, raw]) != seal:
                raise ValueError("receipt changed")
            rows[name] = {"request": req, "reserved": reserve, "cost": cost, "response": raw}
        return rows

    def spending(self):
        with self.transaction() as db:
            rows = self._receipts(db)
        return {
            "calls": len(rows),
            "paid_micro_usd": sum(v["cost"] or 0 for v in rows.values()),
            "pending": {k: r["reserved"] for k, r in rows.items() if r["cost"] is None},
            "budget_micro_usd": self.cap,
        }

    def request(self, name, messages, provider, pricing, reserve=6000):
        """Amounts are conservative estimated micro-USD, not provider invoices."""
        req = digest([self.design, messages])
        if type(reserve) is not int or reserve <= 0:
            raise ValueError("invalid reserve")
        with self.transaction() as db:
            receipts = self._receipts(db)
            if name in receipts:
                row = receipts[name]
                if row["request"] != req:
                    raise ValueError("request drift")
                if row["response"] is None:
                    raise ValueError("check unresolved bill before retrying")
                return json.loads(row["response"])
            if provider is None:
                raise ValueError("offline replay has no receipt")
            spent = sum(
                v["reserved"] if v["cost"] is None else v["cost"] for v in receipts.values()
            )
            if spent + reserve > self.cap:
                raise BudgetExhausted("project budget exhausted")
            if self.pool:
                funding.reserve(db, self.project, name, req, reserve)
            db.execute(
                "INSERT INTO calls VALUES (?,?,?,NULL,NULL,?)",
                (name, req, reserve, digest([name, req, reserve, None, None])),
            )
        response, usage = provider(messages)
        if not isinstance(response, str) or any(
            type(v) is not int or v < 0 for v in usage.values()
        ):
            raise ValueError("invalid receipt")
        cost = math.ceil(pricing(usage) * 1_000_000)
        if not 0 <= cost <= reserve:
            raise ValueError("invalid cost or exceeded reserve; audit provider")
        raw = json.dumps({"text": response, "usage": usage}, allow_nan=False)
        with self.transaction() as db:
            if self.pool:
                funding.settle(db, self.project, name, req, cost)
            updated = db.execute(
                """UPDATE calls SET cost=?,response=?,seal=?
               WHERE name=? AND request=? AND response IS NULL""",
                (cost, raw, digest([name, req, reserve, cost, raw]), name, req),
            )
            if updated.rowcount != 1:
                raise ValueError("reservation changed")
        return json.loads(raw)
