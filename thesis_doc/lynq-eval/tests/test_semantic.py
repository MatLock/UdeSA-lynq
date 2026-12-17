"""Semantic matching helpers, with a fake embedding table (no model, no network)."""

import unittest

try:
    import numpy as np
except ImportError:  # the standard-library suite still runs without numpy
    np = None

if np is not None:
    from lynq_eval import semantic


class _FakeEmbeddings:
    """2-D unit vectors: 'a…' terms point one way, 'b…' terms the other."""

    def matrix(self, terms):
        rows = []
        for term in terms:
            angle = 0.0 if term.lower().startswith("a") else 1.5
            if "near" in term:
                angle += 0.3
            rows.append([np.cos(angle), np.sin(angle)])
        return np.asarray(rows, dtype=np.float32)


@unittest.skipIf(np is None, "numpy not installed")
class SemanticTest(unittest.TestCase):

    def test_best_similarity_picks_the_closest_vocabulary_term(self):
        best = semantic.best_similarity(["alpha"], ["beta", "alpha near"], _FakeEmbeddings())
        self.assertAlmostEqual(float(best[0]), float(np.cos(0.3)), places=5)

    def test_a_canonical_exact_match_always_scores_one(self):
        best = semantic.best_similarity(["Beta."], ["beta"], _FakeEmbeddings())
        self.assertEqual(float(best[0]), 1.0)

    def test_empty_vocabulary_covers_nothing(self):
        best = semantic.best_similarity(["alpha", "beta"], [], _FakeEmbeddings())
        self.assertEqual(semantic.coverage_at(best, 0.5), 0.0)

    def test_coverage_counts_terms_at_or_above_the_threshold(self):
        best = np.asarray([1.0, 0.8, 0.4], dtype=np.float32)
        self.assertAlmostEqual(semantic.coverage_at(best, 0.8), 200 / 3, places=4)
        self.assertAlmostEqual(semantic.coverage_at(best, 0.3), 100.0)

    def test_unique_terms_drop_spelling_variants(self):
        self.assertEqual(semantic.unique_terms(["Email Marketing.", "email marketing", " SQL "]),
                         ["Email Marketing.", "SQL"])


if __name__ == "__main__":
    unittest.main()
