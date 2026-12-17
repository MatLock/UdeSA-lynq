"""Matching by meaning: a requirement is covered when some resume term is close enough to it.

Terms are embedded with a local multilingual sentence model served by Ollama
(nothing leaves the machine) and compared by cosine similarity. Vectors are
cached in data/<...>/embeddings_<model>.jsonl so a run never embeds a term twice.

Needs numpy, so it is imported only by the semantic analysis, never by the
standard-library parts of lynq_eval.
"""

from __future__ import annotations

import json
import urllib.request
from collections.abc import Iterable, Sequence
from pathlib import Path

import numpy as np

from lynq_eval import store
from lynq_eval.score import canonical

MODEL = "paraphrase-multilingual"
OLLAMA_URL = "http://127.0.0.1:11434/api/embed"
_BATCH = 64


def cache_path(model: str = MODEL) -> Path:
    return store.DATA / f"embeddings_{model}.jsonl"


def _key(term: str) -> str:
    return " ".join(term.split())


class Embeddings:
    """Unit-length vectors for terms, from the cache or from Ollama."""

    def __init__(self, model: str = MODEL):
        self.model = model
        self.path = cache_path(model)
        self.vectors: dict[str, np.ndarray] = {}
        for row in store.read_jsonl(self.path):
            self.vectors[row["text"]] = np.asarray(row["vector"], dtype=np.float32)

    def _request(self, texts: list[str]) -> list[list[float]]:
        body = json.dumps({"model": self.model, "input": texts}).encode()
        request = urllib.request.Request(OLLAMA_URL, data=body, headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=300) as response:
            return json.loads(response.read())["embeddings"]

    def ensure(self, terms: Iterable[str]) -> int:
        """Embed every term not cached yet; returns how many were embedded."""
        missing = sorted({_key(t) for t in terms if t and _key(t)} - set(self.vectors))
        for start in range(0, len(missing), _BATCH):
            batch = missing[start:start + _BATCH]
            rows = []
            for text, vector in zip(batch, self._request(batch)):
                array = np.asarray(vector, dtype=np.float32)
                array /= np.linalg.norm(array) or 1.0
                self.vectors[text] = array
                rows.append({"text": text, "vector": [round(float(x), 6) for x in array]})
            store.append_jsonl(self.path, rows)
        return len(missing)

    def matrix(self, terms: Sequence[str]) -> np.ndarray:
        return np.stack([self.vectors[_key(t)] for t in terms]) if terms else np.zeros((0, 1), dtype=np.float32)


def unique_terms(names: Iterable[str] | None) -> list[str]:
    """Distinct terms by canonical form, keeping the first spelling seen."""
    seen: dict[str, str] = {}
    for name in names or []:
        if name and name.strip() and canonical(name) not in seen:
            seen[canonical(name)] = name.strip()
    return list(seen.values())


def best_similarity(required: Sequence[str], vocabulary: Sequence[str], embeddings: Embeddings) -> np.ndarray:
    """For each required term, its highest cosine similarity to any vocabulary term.

    A term equal to a vocabulary term after canonicalization scores 1.0, so exact
    matches are never lost to a model that places them below a threshold.
    """
    if not required:
        return np.zeros(0, dtype=np.float32)
    if not vocabulary:
        return np.zeros(len(required), dtype=np.float32)
    similarity = embeddings.matrix(required) @ embeddings.matrix(vocabulary).T
    best = similarity.max(axis=1)
    exact = {canonical(v) for v in vocabulary}
    for index, term in enumerate(required):
        if canonical(term) in exact:
            best[index] = 1.0
    return best


def coverage_at(best: np.ndarray, threshold: float) -> float:
    """Share of required terms whose best similarity reaches the threshold, as a percentage."""
    if best.size == 0:
        return 0.0
    return 100.0 * float((best >= threshold).mean())
