"""Select a single falsification attempt based on past sensitivity, not current answers."""

from collections import defaultdict
from math import log, sqrt


class Reviewer:
    """Each observed change counts once, regardless of the direction."""

    def __init__(self, transfer=True):
        self.transfer = transfer
        self.stats = defaultdict(lambda: [0, 0])

    def _key(self, topic, test):
        return (None if self.transfer else topic, test)

    def pick(self, topic, menu):
        if not menu or len(set(menu)) != len(menu):
            raise ValueError("need distinct diagnostics")
        history = {t: self.stats[self._key(topic, t)] for t in menu}
        total = sum(n for n, _ in history.values())

        def index(test):
            n, hit = history[test]
            return hit / n + sqrt(2 * log(1 + total) / n) if n else float("inf")

        return max(menu, key=index)

    def observe(self, topic, test, before, after):
        if any(type(v) not in (int, float) or not 0 <= v <= 1 for v in (before, after)):
            raise ValueError("invalid score")
        stats = self.stats[self._key(topic, test)]
        stats[0] += 1
        stats[1] += int(before != after)
