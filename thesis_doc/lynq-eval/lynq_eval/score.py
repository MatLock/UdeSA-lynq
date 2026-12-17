"""LyNQ score and the variants the evaluation compares.

``production`` is a line-by-line port of lynq-app-backend's
``LyNQScoreCalculator``: the candidate vocabulary is the union of the
candidate's skills and similarity tags, and the score is the best of two
coverages of that vocabulary — the job's skills and the job's tags — as a
rounded percentage. Matching is exact after trim and lower-case.

The other variants are ablations of that formula. They take the same four
lists so the evaluation can score every pair with every variant.

The ``*_norm`` variants run the same formulas on names put in a canonical form
first (``canonical``): no accents, no punctuation around words, no hyphens or
slashes inside them. They measure what looser text matching would gain, and
are not what the platform does today.
"""

from __future__ import annotations

import math
import re
import unicodedata
from collections.abc import Callable, Iterable

Names = Iterable[str] | None


def normalize(*name_lists: Names) -> set[str]:
    """Trim, lower-case and drop empty names, merging every list into one set."""
    return {
        name.strip().lower()
        for names in name_lists
        if names is not None
        for name in names
        if name is not None and name.strip()
    }


def coverage_ratio(required: set[str], vocabulary: set[str]) -> float:
    """Share of ``required`` found in ``vocabulary``, 0.0 when nothing is required."""
    if not required:
        return 0.0
    return len(required & vocabulary) / len(required)


def java_round(value: float) -> int:
    """Java's ``Math.round(double)``: half rounds up, unlike Python's ``round``."""
    return math.floor(value + 0.5)


def coverage(required: set[str], vocabulary: set[str]) -> int:
    """Coverage as the backend computes it: a rounded integer percentage."""
    return java_round(coverage_ratio(required, vocabulary) * 100)


def production(job_skills: Names, job_tags: Names, user_skills: Names, user_tags: Names) -> int:
    """The score the deployed platform shows (``LyNQScoreCalculator.score``)."""
    vocabulary = normalize(user_skills, user_tags)
    if not vocabulary:
        return 0
    skills, tags = normalize(job_skills), normalize(job_tags)
    if not skills and not tags:
        return 0
    return max(coverage(skills, vocabulary), coverage(tags, vocabulary))


def literal(job_skills: Names, job_tags: Names, user_skills: Names, user_tags: Names) -> int:
    """Baseline: the job's skills against the candidate's skills, no tags anywhere.

    Equal to the backend's two-argument ``score(jobSkills, userSkills)``.
    """
    return production(job_skills, None, user_skills, None)


def tags_only(job_skills: Names, job_tags: Names, user_skills: Names, user_tags: Names) -> int:
    """The job's tags against the candidate's tags, no skills anywhere."""
    return production(None, job_tags, None, user_tags)


def union(job_skills: Names, job_tags: Names, user_skills: Names, user_tags: Names) -> int:
    """One coverage over the job's skills and tags together, instead of the max of two."""
    vocabulary = normalize(user_skills, user_tags)
    return coverage(normalize(job_skills, job_tags), vocabulary)


def weighted(alpha: float) -> Callable[[Names, Names, Names, Names], float]:
    """``alpha`` × skill coverage + (1 − alpha) × tag coverage, over the full vocabulary.

    Returned unrounded: it exists to be fitted, and rounding would only add ties.
    """
    if not 0.0 <= alpha <= 1.0:
        raise ValueError("alpha must be within [0, 1]")

    def score(job_skills: Names, job_tags: Names, user_skills: Names, user_tags: Names) -> float:
        vocabulary = normalize(user_skills, user_tags)
        skills = coverage_ratio(normalize(job_skills), vocabulary)
        tags = coverage_ratio(normalize(job_tags), vocabulary)
        return 100 * (alpha * skills + (1 - alpha) * tags)

    return score


_JOINERS = re.compile(r"[-_/]+")
_PUNCTUATION = re.compile(r"[^\w\s+#.]")


def canonical(name: str) -> str:
    """A skill name in a form that survives how people type it.

    "Email Marketing." -> "email marketing", "Comunicación" -> "comunicacion",
    "E-commerce" -> "ecommerce", "CI/CD" -> "cicd", "Cloud / DevOps" -> "cloud devops".
    "+" and "#" are kept (C++, C#) and so are dots inside a word (node.js).
    """
    text = unicodedata.normalize("NFKD", name)
    text = "".join(char for char in text if not unicodedata.combining(char)).lower()
    text = _JOINERS.sub("", text)
    text = _PUNCTUATION.sub(" ", text)
    return " ".join(token.strip(".") for token in text.split() if token.strip("."))


def normalized(variant: Callable[[Names, Names, Names, Names], float]) -> Callable[[Names, Names, Names, Names], float]:
    """The same variant, run on canonical names."""

    def score(job_skills: Names, job_tags: Names, user_skills: Names, user_tags: Names) -> float:
        lists = [[canonical(name) for name in names if name] if names else names
                 for names in (job_skills, job_tags, user_skills, user_tags)]
        return variant(*lists)

    return score


VARIANTS: dict[str, Callable[[Names, Names, Names, Names], float]] = {
    "literal": literal,
    "tags_only": tags_only,
    "production": production,
    "union": union,
    "literal_norm": normalized(literal),
    "tags_only_norm": normalized(tags_only),
    "production_norm": normalized(production),
    "union_norm": normalized(union),
}
