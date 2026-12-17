import math
import unittest

from lynq_eval import metrics, stability


class RankTest(unittest.TestCase):

    def test_average_ranks_share_positions_on_ties(self):
        self.assertEqual(metrics.average_ranks([10, 20, 20, 30]), [1, 2.5, 2.5, 4])

    def test_spearman_is_one_on_the_same_order(self):
        self.assertAlmostEqual(metrics.spearman([1, 2, 3], [10, 20, 30]), 1.0)

    def test_spearman_is_none_on_a_constant_side(self):
        self.assertIsNone(metrics.spearman([5, 5, 5], [1, 2, 3]))

    def test_kendall_tau_b_on_reversed_order(self):
        self.assertAlmostEqual(metrics.kendall_tau_b([1, 2, 3], [3, 2, 1]), -1.0)

    def test_kendall_tau_b_with_ties(self):
        # scipy.stats.kendalltau([1, 2, 2, 3], [1, 2, 3, 3]).statistic == 0.8
        self.assertAlmostEqual(metrics.kendall_tau_b([1, 2, 2, 3], [1, 2, 3, 3]), 0.8)


class NdcgTest(unittest.TestCase):

    def test_perfect_order_scores_one(self):
        self.assertAlmostEqual(metrics.ndcg_at_k([90, 50, 10], [3, 1, 0], k=3), 1.0)

    def test_reversed_order_scores_below_one(self):
        self.assertLess(metrics.ndcg_at_k([10, 50, 90], [3, 1, 0], k=3), 1.0)

    def test_ties_get_the_average_discount(self):
        # Both items tied at the top: each gets (1 + 1/log2(3)) / 2.
        shared = (1 + 1 / math.log2(3)) / 2
        expected = (7 * shared + 1 * shared) / (7 + 1 / math.log2(3))
        self.assertAlmostEqual(metrics.ndcg_at_k([50, 50], [3, 1], k=2), expected)

    def test_is_none_without_relevant_items(self):
        self.assertIsNone(metrics.ndcg_at_k([1, 2], [0, 0], k=2))


class AgreementTest(unittest.TestCase):

    def test_kappa_is_one_on_identical_labels(self):
        self.assertAlmostEqual(metrics.quadratic_weighted_kappa([0, 1, 2, 3], [0, 1, 2, 3]), 1.0)

    def test_kappa_penalizes_far_disagreements_more(self):
        near = metrics.quadratic_weighted_kappa([0, 1, 2, 3, 3], [0, 1, 2, 2, 3])
        far = metrics.quadratic_weighted_kappa([0, 1, 2, 3, 3], [0, 1, 2, 0, 3])
        self.assertGreater(near, far)

    def test_auc_counts_ties_as_half(self):
        self.assertAlmostEqual(metrics.auc([1, 1], [True, False]), 0.5)
        self.assertAlmostEqual(metrics.auc([2, 1], [True, False]), 1.0)

    def test_permutation_p_is_one_for_no_difference(self):
        self.assertAlmostEqual(metrics.paired_permutation_p([0.0, 0.0, 0.0]), 1.0)

    def test_permutation_p_is_small_for_a_consistent_difference(self):
        self.assertLess(metrics.paired_permutation_p([0.2] * 10), 0.01)

    def test_bootstrap_ci_contains_the_mean(self):
        low, high = metrics.bootstrap_ci([0.1, 0.2, 0.3, 0.4], iterations=2000)
        self.assertLessEqual(low, 0.25)
        self.assertGreaterEqual(high, 0.25)


class StabilityTest(unittest.TestCase):

    def test_pairwise_jaccard_of_identical_runs_is_one(self):
        self.assertEqual(stability.mean_pairwise_jaccard([["A", "b"], ["a", "B"]]), 1.0)

    def test_pairwise_jaccard_needs_two_runs(self):
        self.assertIsNone(stability.mean_pairwise_jaccard([["a"]]))

    def test_near_miss_found_for_a_reworded_tag(self):
        self.assertEqual(
            stability.near_misses(["Asynchronous Messaging"], ["Asynchronous Messaging Systems"]),
            [("asynchronous messaging", "asynchronous messaging systems")],
        )

    def test_exact_match_is_not_a_near_miss(self):
        self.assertEqual(stability.near_misses(["Java"], ["java"]), [])


if __name__ == "__main__":
    unittest.main()
