"""One-month instrument adapter for time-ordered campaigns."""

from functools import lru_cache

import numpy as np
from scipy.ndimage import gaussian_filter

from .lab_math import compile_formula, fields
from .lab_stats import concordance, simpler_control
from .survey import digest


class MonthlyImages:
    """The scheduler receives only scalars. Months are memoized across arms."""

    def __init__(self, data, source):
        self.source = source
        self.images = data["images"]
        self.dates = data["dates"].tolist()
        if len(set(self.dates)) != len(self.dates) or self.dates != sorted(self.dates):
            raise ValueError("invalid chronology")
        self.results = {}
        self.frames = lru_cache(maxsize=2)(self._frames)

    def read(self, month):
        ids = [d for d in self.dates if d.startswith(month)]
        return {"month": month, "ids": ids, "source": digest([self.source, ids])}

    def _frames(self, month):
        return [
            (fields(a), fields(b), fields(gaussian_filter(b, 1.25)))
            for d, (a, b) in zip(self.dates, self.images)
            if d.startswith(month)
        ]

    def evaluate(self, batch, code):
        month = batch["month"]
        if self.read(month) != batch:
            raise ValueError("foreign input")
        key = (month, code)
        if key not in self.results:
            method = compile_formula(code)
            with np.errstate(all="raise"):
                values = np.array([[method(frame) for frame in row] for row in self.frames(month)])
            r = concordance(batch["ids"], values[:, [0, 1]])
            blur = concordance(batch["ids"], values[:, [0, 2]])
            self.results[key] = {
                "score": r["score"],
                "blur": blur["score"],
                "ties": r["ties"],
                "pairs": r["wins"] + r["losses"] + r["ties"],
                "wins": r["wins"],
                "losses": r["losses"],
                "values": values.tolist(),
            }
        return self.results[key]

    def measure(self, batch, code):
        metrics = self.evaluate(batch, code)
        control = simpler_control(code)
        plain = self.evaluate(batch, control)
        return {
            **metrics,
            "simple": plain["score"],
            "control": control,
            "simple_blur": plain["blur"],
        }
