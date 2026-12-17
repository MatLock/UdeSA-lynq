"""How much the LLM extraction changes between runs, and why matches are missed.

Similarity tags match only on exact text, and the posting's tags and the
resume's tags come from two independent generations. ``near_misses`` finds the
pairs of terms that mean the same thing but would never match.
"""

from __future__ import annotations

import itertools
import re
from collections.abc import Iterable, Sequence

from lynq_eval.score import normalize

_WORD = re.compile(r"[a-z0-9áéíóúñü+#.]+")


def jaccard(a: set[str], b: set[str]) -> float:
    if not a and not b:
        return 1.0
    return len(a & b) / len(a | b)


def mean_pairwise_jaccard(name_lists: Sequence[Iterable[str]]) -> float | None:
    """Average Jaccard over every pair of runs; None with fewer than two runs."""
    sets = [normalize(names) for names in name_lists]
    pairs = list(itertools.combinations(sets, 2))
    if not pairs:
        return None
    return sum(jaccard(a, b) for a, b in pairs) / len(pairs)


def tokens(term: str) -> set[str]:
    return set(_WORD.findall(term.lower()))


def near_misses(job_terms: Iterable[str], cv_terms: Iterable[str],
                threshold: float = 0.5) -> list[tuple[str, str]]:
    """Job terms that miss every exact match but share most words with a resume term.

    ("asynchronous messaging", "asynchronous messaging systems") is a near miss;
    ("java", "java") is a match and is not reported.
    """
    job_set, cv_set = normalize(job_terms), normalize(cv_terms)
    misses = []
    for job_term in sorted(job_set - cv_set):
        job_tokens = tokens(job_term)
        best = max(
            ((jaccard(job_tokens, tokens(cv_term)), cv_term) for cv_term in cv_set),
            default=(0.0, None),
        )
        if best[1] is not None and best[0] >= threshold:
            misses.append((job_term, best[1]))
    return misses
