"""Parity of the Python port with lynq-app-backend's LyNQScoreCalculator.

The first cases are the ones lynq-app-backend's UserServiceTest asserts; the
rest pin the calculator's edge behaviour (normalization, rounding, empties).
"""

import unittest

from lynq_eval import score


class ProductionParityTest(unittest.TestCase):

    def test_scores_the_tags_when_they_match_better_than_the_skills(self):
        # UserServiceTest.getUserApplicationsScoresLynqOnTheCapabilityTagsWhenTheyMatchBetterThanTheSkills
        self.assertEqual(score.production(
            ["Java", "Kafka", "Terraform"],
            ["Backend Development", "Asynchronous Messaging"],
            ["Java"],
            ["Backend Development", "Asynchronous Messaging"],
        ), 100)

    def test_is_zero_when_the_candidate_has_no_vocabulary(self):
        # UserServiceTest.getUserApplicationsScoresLynqZeroWhenCandidateHasNoSkills
        self.assertEqual(score.production(["Java", "Kafka"], ["Backend"], [], []), 0)

    def test_keeps_the_skill_score_when_the_job_has_no_tags(self):
        self.assertEqual(score.production(["Java", "Kafka"], [], ["Java"], []), 50)

    def test_is_zero_when_the_job_lists_nothing(self):
        self.assertEqual(score.production([], [], ["Java"], ["Backend"]), 0)

    def test_matches_after_trim_and_lower_case(self):
        self.assertEqual(score.production(["  JAVA "], None, ["java"], None), 100)

    def test_ignores_nulls_and_blank_names(self):
        self.assertEqual(score.production(["Java", None, " "], None, ["Java", None], None), 100)

    def test_rounds_half_up_like_java(self):
        # 1/8 = 12.5 %: Java's Math.round gives 13, Python's round would give 12.
        self.assertEqual(score.production(list("abcdefgh"), None, ["a"], None), 13)

    def test_rounds_to_the_nearest_percentage(self):
        self.assertEqual(score.production(["a", "b", "c"], None, ["a"], None), 33)

    def test_a_candidate_tag_can_cover_a_job_skill(self):
        self.assertEqual(score.production(["Kubernetes"], [], [], ["kubernetes"]), 100)


class VariantTest(unittest.TestCase):

    JOB_SKILLS = ["Java", "Kafka", "Terraform"]
    JOB_TAGS = ["Backend Development", "Asynchronous Messaging"]
    USER_SKILLS = ["Java", "RabbitMQ"]
    USER_TAGS = ["Backend Development", "Asynchronous Messaging"]

    def _args(self):
        return self.JOB_SKILLS, self.JOB_TAGS, self.USER_SKILLS, self.USER_TAGS

    def test_literal_ignores_every_tag(self):
        self.assertEqual(score.literal(*self._args()), 33)

    def test_tags_only_ignores_every_skill(self):
        self.assertEqual(score.tags_only(*self._args()), 100)

    def test_union_covers_skills_and_tags_together(self):
        self.assertEqual(score.union(*self._args()), 60)

    def test_production_never_scores_below_literal(self):
        self.assertGreaterEqual(score.production(*self._args()), score.literal(*self._args()))

    def test_weighted_interpolates_between_the_two_coverages(self):
        self.assertAlmostEqual(score.weighted(1.0)(*self._args()), 100 / 3)
        self.assertAlmostEqual(score.weighted(0.0)(*self._args()), 100.0)
        self.assertAlmostEqual(score.weighted(0.5)(*self._args()), (100 / 3 + 100) / 2)

    def test_weighted_rejects_an_alpha_outside_the_unit_interval(self):
        with self.assertRaises(ValueError):
            score.weighted(1.5)


class CanonicalTest(unittest.TestCase):

    def test_drops_trailing_punctuation(self):
        self.assertEqual(score.canonical("Email Marketing."), "email marketing")

    def test_drops_accents(self):
        self.assertEqual(score.canonical("Comunicación"), "comunicacion")

    def test_joins_hyphenated_and_slashed_words(self):
        self.assertEqual(score.canonical("E-commerce"), "ecommerce")
        self.assertEqual(score.canonical("CI/CD"), "cicd")

    def test_separates_spaced_slashes(self):
        self.assertEqual(score.canonical("Cloud / DevOps"), "cloud devops")

    def test_keeps_language_symbols_and_inner_dots(self):
        self.assertEqual(score.canonical("C#"), "c#")
        self.assertEqual(score.canonical("C++"), "c++")
        self.assertEqual(score.canonical("Node.js"), "node.js")

    def test_collapses_spaces_and_brackets(self):
        self.assertEqual(score.canonical("  (Microsoft   Excel) "), "microsoft excel")


class NormalizedVariantTest(unittest.TestCase):

    def test_literal_norm_matches_what_exact_literal_misses(self):
        args = (["Email Marketing", "E-commerce"], None, ["email marketing.", "Ecommerce"], None)
        self.assertEqual(score.literal(*args), 0)
        self.assertEqual(score.VARIANTS["literal_norm"](*args), 100)

    def test_normalized_variants_leave_the_production_port_untouched(self):
        args = (["Comunicación"], None, ["comunicacion"], None)
        self.assertEqual(score.production(*args), 0)
        self.assertEqual(score.VARIANTS["production_norm"](*args), 100)

    def test_normalized_variant_handles_missing_lists(self):
        self.assertEqual(score.VARIANTS["tags_only_norm"](None, None, None, None), 0)


if __name__ == "__main__":
    unittest.main()
