"""Sequential screening for fixed proxies. Never a claim of physical identification."""

import math
from dataclasses import dataclass
from datetime import datetime

from .journal import Journal
from .survey import digest

BET = 0.8


@dataclass(frozen=True)
class Record:
    capital: float = 1.0
    active: bool = False
    observations: int = 0
    ever: bool = False


def update(old, score, boundary):
    if score is None:
        return old, "missing"
    if type(score) not in (int, float) or not 0 <= score <= 1:
        raise ValueError("invalid monthly agreement")
    new = old.capital * (1 + BET * (2 * score - 1))
    if not math.isfinite(new):
        raise ValueError("nonfinite evidence")
    active = new >= boundary
    if old.active and not active:
        action = "withdraw"
    elif not old.active and active:
        action = "restore" if old.ever else "promote"
    else:
        action = "monitor"
    return Record(new, active, old.observations + 1, old.ever or active), action


class Monitor:
    """One immutable set of bounded measurements. Never reset wealth after withdrawal."""

    def __init__(self, path, methods, source):
        if not methods:
            raise ValueError("no topics")
        self.boundary = 20 * len(methods)
        self.methods = sorted(methods)
        self.log = Journal(
            path,
            {
                "task": "descriptive-monthly-screen-v1",
                "methods": methods,
                "source": source,
                "bet": BET,
                "boundary": self.boundary,
            },
        )
        self.states = dict.fromkeys(self.methods, Record())
        history = self.log.events()
        self.last = history[0]["seal"]
        self.month = ""
        self.entries = {}
        for event in history[1:]:
            body = event["body"]
            self.observe(body["month"], body["scores"], body["input"], existing=event)

    def observe(self, month, scores, source, *, existing=None):
        if (
            len(month) != 6
            or not month.isascii()
            or not month.isdigit()
            or datetime.strptime(month, "%Y%m").strftime("%Y%m") != month
            or sorted(scores) != self.methods
            or not source
        ):
            raise ValueError("invalid batch")
        if month in self.entries:
            prev = self.entries[month]
            if existing or digest([scores, source]) != digest(
                [prev["scores"], prev["input"]]
            ):
                raise ValueError("revised inputs require a separate study")
            return prev["actions"].copy()
        if month <= self.month:
            raise ValueError("out of order")
        next_states, actions = {}, {}
        for k in self.methods:
            next_states[k], actions[k] = update(
                self.states[k], scores[k], self.boundary
            )
        body = {
            "month": month,
            "scores": scores.copy(),
            "input": source,
            "actions": actions,
            "capital": {k: v.capital for k, v in next_states.items()},
        }
        name = "screen/" + month
        if existing is not None:
            if existing["name"] != name or existing["body"] != body:
                raise ValueError("rule replay mismatch")
            seal = existing["seal"]
        else:
            seal = self.log.append(name, body, self.last)
        self.last, self.month, self.states = seal, month, next_states
        self.entries[month] = body
        return actions.copy()
