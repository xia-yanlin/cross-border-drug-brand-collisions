"""Brand-family-clustered permutation test, whole-family bootstrap and exact Clopper-Pearson intervals."""
from collections import Counter, defaultdict
from functools import lru_cache
import numpy as np
from scipy.stats import beta, binomtest
SEED, DRAWS = 20261206, 10000

@lru_cache(maxsize=4096)
def rate(count, n):
    if not n:
        return {"count": 0, "n": 0, "rate": None, "ci95": None}
    low = float(beta.ppf(.025, count, n - count + 1)) if count else 0.0
    high = float(beta.ppf(.975, count + 1, n - count)) if count < n else 1.0
    return {"count": count, "n": n, "rate": count / n, "ci95": [low, high]}


@lru_cache(maxsize=512)
def cluster_inference(clusters):
    # Dynamic programming counts all sign allocations exactly, including ties.
    distribution = Counter({0: 1})
    observed = abs(sum(delta for delta, _ in clusters))
    for delta, _ in clusters:
        if delta:
            next_distribution = Counter()
            for total, weight in distribution.items():
                next_distribution[total + delta] += weight
                next_distribution[total - delta] += weight
            distribution = next_distribution
    p_family = sum(weight for total, weight in distribution.items() if abs(total) >= observed)
    p_family /= sum(distribution.values())
    counts = np.asarray(clusters)
    indexes = np.random.default_rng(SEED).integers(0, len(counts), size=(DRAWS, len(counts)))
    sums = counts[indexes].sum(axis=1)
    return np.quantile(sums[:, 0] / sums[:, 1], [.025, .975]).tolist(), p_family


def paired(left, right):
    """Maps of pair key to (family, endpoint). Delta is right minus left."""
    families = defaultdict(lambda: [0, 0])
    cells = Counter()
    for key in sorted(left.keys() & right.keys()):
        family, a = left[key]
        other_family, b = right[key]
        if family != other_family:
            raise ValueError(f"Family mismatch for paired item {key}")
        if a is None or b is None:
            continue
        cells[int(a), int(b)] += 1
        families[family][0] += int(b) - int(a)
        families[family][1] += 1
    n = sum(cells.values())
    gain, loss = cells[0, 1], cells[1, 0]
    interval, p_family = (cluster_inference(tuple(tuple(families[f]) for f in sorted(families)))
                          if n else (None, None))
    return {
        "paired_n": n, "families": len(families),
        "left": rate(loss + cells[1, 1], n), "right": rate(gain + cells[1, 1], n),
        "neither": cells[0, 0], "left_only": loss, "right_only": gain, "both": cells[1, 1],
        "delta_right_minus_left": (gain - loss) / n if n else None,
        "family_bootstrap_delta_ci95": interval, "family_permutation_p": p_family,
        "mcnemar_exact_p": (binomtest(gain, gain + loss).pvalue if gain + loss else 1.0) if n else None,
    }
