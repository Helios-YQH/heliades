"""Independent numerical check from the prepared packet. No model or expression evaluator."""
import json
import sys
from itertools import combinations
from pathlib import Path
import numpy as np
from scipy.ndimage import gaussian_filter as blur
from scipy.stats import binomtest

y, x = np.indices((300, 300)) - 149.5
radius = np.hypot(y, x) / 150
index = np.minimum(142, np.floor(150 * radius).astype(int))
rings = [np.where((index == i) & (radius < 143/150)) for i in range(143)]
core = radius <= .85


def pair_stats(frame):
    x = frame.astype(float) / np.median(frame[core])
    profile = np.array([np.median(x[k]) for k in rings])
    contrast = x / profile[index] - 1
    residual = (blur(contrast, 2) - blur(contrast, 8))[core]
    return np.where(residual > .04, residual, 0).mean(), residual.std()


def check(path, report):
    expected = report["validation"]["body"]
    with np.load(path) as packet:
        dates, images = packet["dates"], packet["images"]
    values = np.array([[pair_stats(a), pair_stats(b), pair_stats(blur(b, 1.25))]
                       for a, b in images])
    scores = []
    for month in sorted(set(d[:6] for d in dates)):
        ids = [i for i, d in enumerate(dates) if d.startswith(month)]
        if len(ids) < 2:
            continue
        row = expected["measurements"][month]
        signs = np.sign([values[i] - values[j] for i, j in combinations(ids, 2)])
        estimates = (1 + (signs[:, :1] * signs[:, 1:]).mean(0)) / 2
        np.testing.assert_allclose(estimates, [row["aligned"], row["blurred"]], atol=1e-12, rtol=0)
        scores.append(estimates[0])
    delta = np.array(scores)[:, 0] - .5
    wins, losses = int(sum(delta > 0)), int(sum(delta < 0))
    p = binomtest(wins, wins + losses, alternative="greater").pvalue
    np.testing.assert_allclose([len(scores), wins, losses, p],
                               [expected[k] for k in ("groups","wins","losses","p_one_sided")])
    print(len(scores), wins, losses, p, np.mean(scores, axis=0))


if __name__ == "__main__":
    check(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()))
