"""Agreement and ranking metrics, standard library only.

Scores are integers, so ties are common; every rank metric here is tie-aware
rather than breaking ties in some arbitrary order that would bias the result.
"""

from __future__ import annotations

import itertools
import math
import random
from collections.abc import Sequence


def average_ranks(values: Sequence[float]) -> list[float]:
    """1-based ascending ranks, tied values sharing the average of their positions."""
    order = sorted(range(len(values)), key=lambda i: values[i])
    ranks = [0.0] * len(values)
    start = 0
    while start < len(order):
        end = start
        while end + 1 < len(order) and values[order[end + 1]] == values[order[start]]:
            end += 1
        for position in range(start, end + 1):
            ranks[order[position]] = (start + end) / 2 + 1
        start = end + 1
    return ranks


def _pearson(x: Sequence[float], y: Sequence[float]) -> float | None:
    mean_x, mean_y = sum(x) / len(x), sum(y) / len(y)
    cov = sum((a - mean_x) * (b - mean_y) for a, b in zip(x, y))
    var_x = sum((a - mean_x) ** 2 for a in x)
    var_y = sum((b - mean_y) ** 2 for b in y)
    if var_x == 0 or var_y == 0:
        return None
    return cov / math.sqrt(var_x * var_y)


def spearman(x: Sequence[float], y: Sequence[float]) -> float | None:
    """Spearman's rho; None when either side is constant."""
    return _pearson(average_ranks(x), average_ranks(y))


def kendall_tau_b(x: Sequence[float], y: Sequence[float]) -> float | None:
    """Kendall's tau-b; None when either side is constant."""
    concordant = discordant = ties_x = ties_y = 0
    for i, j in itertools.combinations(range(len(x)), 2):
        dx, dy = x[i] - x[j], y[i] - y[j]
        if dx == 0 and dy == 0:
            continue
        if dx == 0:
            ties_x += 1
        elif dy == 0:
            ties_y += 1
        elif (dx > 0) == (dy > 0):
            concordant += 1
        else:
            discordant += 1
    denominator = math.sqrt((concordant + discordant + ties_x) * (concordant + discordant + ties_y))
    if denominator == 0:
        return None
    return (concordant - discordant) / denominator


def _discount(position: int, k: int) -> float:
    return 1 / math.log2(position + 1) if position <= k else 0.0


def ndcg_at_k(scores: Sequence[float], labels: Sequence[float], k: int) -> float | None:
    """NDCG@k with gain 2^label − 1, tie-aware (McSherry & Najork, 2008).

    Items with the same score share the average discount of the positions they
    occupy together. None when no item is relevant (the ideal DCG is zero).
    """
    gains = [2 ** label - 1 for label in labels]
    ideal = sorted(gains, reverse=True)
    ideal_dcg = sum(gain * _discount(position, k) for position, gain in enumerate(ideal, start=1))
    if ideal_dcg == 0:
        return None

    order = sorted(range(len(scores)), key=lambda i: -scores[i])
    dcg, start = 0.0, 0
    while start < len(order):
        end = start
        while end + 1 < len(order) and scores[order[end + 1]] == scores[order[start]]:
            end += 1
        shared = sum(_discount(p, k) for p in range(start + 1, end + 2)) / (end - start + 1)
        dcg += sum(gains[order[p]] for p in range(start, end + 1)) * shared
        start = end + 1
    return dcg / ideal_dcg


def quadratic_weighted_kappa(a: Sequence[int], b: Sequence[int], categories: Sequence[int] = (0, 1, 2, 3)) -> float | None:
    """Cohen's kappa with quadratic weights, for two annotators on an ordinal scale."""
    index = {category: i for i, category in enumerate(categories)}
    size, n = len(categories), len(a)
    observed = [[0.0] * size for _ in range(size)]
    for x, y in zip(a, b):
        observed[index[x]][index[y]] += 1
    rows = [sum(row) for row in observed]
    cols = [sum(observed[i][j] for i in range(size)) for j in range(size)]
    weight = lambda i, j: (i - j) ** 2 / (size - 1) ** 2  # noqa: E731
    disagreement = sum(weight(i, j) * observed[i][j] for i in range(size) for j in range(size))
    expected = sum(weight(i, j) * rows[i] * cols[j] / n for i in range(size) for j in range(size))
    if expected == 0:
        return None
    return 1 - disagreement / expected


def auc(scores: Sequence[float], positives: Sequence[bool]) -> float | None:
    """Probability a positive outranks a negative, ties counting half."""
    pos = [s for s, p in zip(scores, positives) if p]
    neg = [s for s, p in zip(scores, positives) if not p]
    if not pos or not neg:
        return None
    wins = sum(1.0 if p > q else 0.5 if p == q else 0.0 for p in pos for q in neg)
    return wins / (len(pos) * len(neg))


def bootstrap_ci(values: Sequence[float], iterations: int = 10_000, seed: int = 0,
                 confidence: float = 0.95) -> tuple[float, float]:
    """Percentile bootstrap interval for the mean of per-group values."""
    rng = random.Random(seed)
    means = sorted(
        sum(rng.choice(values) for _ in values) / len(values) for _ in range(iterations)
    )
    tail = (1 - confidence) / 2
    return means[int(tail * iterations)], means[int((1 - tail) * iterations) - 1]


def paired_permutation_p(differences: Sequence[float], iterations: int = 10_000, seed: int = 0) -> float:
    """Two-sided sign-flip test of mean difference = 0; exact up to 16 groups."""
    observed = abs(sum(differences))
    if len(differences) <= 16:
        flips = itertools.product((1, -1), repeat=len(differences))
        totals = [abs(sum(s * d for s, d in zip(signs, differences))) for signs in flips]
        return sum(t >= observed - 1e-12 for t in totals) / len(totals)
    rng = random.Random(seed)
    hits = sum(
        abs(sum(d if rng.random() < 0.5 else -d for d in differences)) >= observed - 1e-12
        for _ in range(iterations)
    )
    return (hits + 1) / (iterations + 1)


def sign_test(differences: Sequence[float], tolerance: float = 1e-9) -> tuple[int, int, int, float, float]:
    """Exact binomial sign test: (wins, ties, losses, two-sided p, one-sided p for wins > losses).

    Ties (|difference| <= tolerance) are dropped, as the standard sign test does.
    """
    wins = sum(d > tolerance for d in differences)
    losses = sum(d < -tolerance for d in differences)
    ties = len(differences) - wins - losses
    n = wins + losses
    if n == 0:
        return wins, ties, losses, 1.0, 1.0
    at_least = lambda k: sum(math.comb(n, i) for i in range(k, n + 1)) / 2 ** n  # noqa: E731
    one_sided = at_least(wins)
    two_sided = min(1.0, 2 * min(one_sided, at_least(losses)))
    return wins, ties, losses, two_sided, one_sided
