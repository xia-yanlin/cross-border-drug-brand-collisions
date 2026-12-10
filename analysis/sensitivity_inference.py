"""Exact and Monte Carlo brand-family-clustered permutation inference."""
from collections import Counter, defaultdict
import numpy as np
SEED, MC_DRAWS = 20261206, 100000

def paired(rows_by_arm, endpoint, left, right, expected, reference_check=None):
    a, b = rows_by_arm[left], rows_by_arm[right]
    keys = sorted(a.keys() & b.keys())
    assert set(keys) == expected, (endpoint, left, right)
    families = defaultdict(int)
    pair_counts = Counter()
    for key in keys:
        family = a[key]["family_id"]
        assert family == b[key]["family_id"]
        before, after = int(a[key][endpoint]), int(b[key][endpoint])
        families[family] += after - before
        pair_counts[before, after] += 1
    deltas = [delta for _, delta in sorted(families.items()) if delta]
    # The frozen statistic sums signed family totals. This weights each family's mean
    # difference by the number of matched pairs in that family.
    observed = abs(sum(deltas))
    n, k = len(keys), len(deltas)
    assert sum(families.values()) == pair_counts[0, 1] - pair_counts[1, 0]
    if k <= 20 or reference_check is not None:
        distribution = Counter({0: 1})
        for delta in deltas:
            next_distribution = Counter()
            for total, count in distribution.items():
                next_distribution[total + delta] += count
                next_distribution[total - delta] += count
            distribution = next_distribution
        exact_hits = sum(count for total, count in distribution.items() if abs(total) >= observed)
        assert sum(distribution.values()) == 2 ** k
    if k <= 20:
        p, method, draws, hits = exact_hits / 2 ** k, "Exact", 2 ** k, exact_hits
    else:
        rng = np.random.default_rng(SEED)
        signs = 2 * rng.integers(0, 2, size=(MC_DRAWS, k), dtype=np.int64) - 1
        hits = int(np.count_nonzero(np.abs(signs @ np.asarray(deltas, dtype=np.int64)) >= observed))
        p, method, draws = (hits + 1) / (MC_DRAWS + 1), "Monte Carlo", MC_DRAWS
    result = {
        "n_pairs": n, "paired_difference_pp": 100 * (sum(deltas) / n),
        "total_included_brand_families": len(families), "k_nonzero": k,
        "family_permutation_p": p, "method": method, "sign_allocations": draws,
        "at_least_as_extreme": hits, "left_only_events": pair_counts[1, 0],
        "right_only_events": pair_counts[0, 1], "both_events": pair_counts[1, 1],
    }
    if reference_check is not None:
        assert reference_check["paired_n"] == n
        assert reference_check["families"] == len(families)
        assert reference_check["delta_right_minus_left"] == sum(deltas) / n
        assert reference_check["family_permutation_p"] == exact_hits / 2 ** k
        result["frozen_exact_p_crosscheck"] = reference_check["family_permutation_p"]
    return result
