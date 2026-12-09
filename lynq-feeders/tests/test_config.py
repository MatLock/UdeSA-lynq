from __future__ import annotations

import unittest
from unittest.mock import patch

from config import DEFAULT_INTERNAL_TOKEN, DEFAULT_SYSTEM_USER_ID, get_settings


class SettingsTest(unittest.TestCase):

    def test_defaults_target_the_local_stack(self):
        settings = self._settings({})

        self.assertEqual(settings.llm_url, "http://localhost:8084/lynq-llm")
        self.assertEqual(settings.backend_url, "http://localhost:8082/lynq-backend-app")
        self.assertEqual(settings.jobs_per_category, 10)
        self.assertEqual(settings.system_user_id, DEFAULT_SYSTEM_USER_ID)

    def test_verify_limits_default_to_forty_checks_and_three_failures(self):
        settings = self._settings({})

        self.assertEqual(settings.verify_max_checks, 40)
        self.assertEqual(settings.verify_max_consecutive_failures, 3)

    def test_verify_limits_come_from_the_environment(self):
        settings = self._settings(
            {"VERIFY_MAX_CHECKS": "10", "VERIFY_MAX_CONSECUTIVE_FAILURES": "5"}
        )

        self.assertEqual(settings.verify_max_checks, 10)
        self.assertEqual(settings.verify_max_consecutive_failures, 5)

    def test_the_internal_token_falls_back_to_the_local_stack_secret(self):
        self.assertEqual(self._settings({}).internal_token, DEFAULT_INTERNAL_TOKEN)

    def test_default_categories_and_sources(self):
        settings = self._settings({})

        self.assertEqual(
            settings.categories,
            [
                "ADMINISTRACION",
                "TECNOLOGIA",
                "CONTABILIDAD",
                "RECURSOS HUMANOS",
                "JAVA",
                "NODEJS",
                "PYTHON",
                "SCALA",
                "BASE DE DATOS",
                "ABOGACIA",
                "COMUNICACION",
                "MARKETING",
                "ECOMMERCE",
                "CALIDAD",
                "INGENIERIA",
                "PETROLEO",
            ],
        )
        self.assertEqual(settings.sources, ["bumeran", "computrabajo"])

    def test_trailing_slashes_are_stripped_from_urls(self):
        settings = self._settings({"LYNQ_LLM_URL": "http://llm:8084/lynq-llm/"})
        self.assertEqual(settings.llm_url, "http://llm:8084/lynq-llm")

    def test_csv_settings_are_trimmed_and_emptied_entries_dropped(self):
        settings = self._settings({"FEEDER_CATEGORIES": " TECNOLOGIA , ,CONTABILIDAD "})
        self.assertEqual(settings.categories, ["TECNOLOGIA", "CONTABILIDAD"])

    def test_a_malformed_number_falls_back_to_the_default(self):
        settings = self._settings({"FEEDER_JOBS_PER_CATEGORY": "diez", "LYNQ_LLM_TIMEOUT": "mucho"})

        self.assertEqual(settings.jobs_per_category, 10)
        self.assertEqual(settings.llm_timeout, 300.0)

    def test_overrides_are_honoured(self):
        settings = self._settings(
            {
                "FEEDER_JOBS_PER_CATEGORY": "3",
                "FEEDER_SOURCES": "computrabajo",
                "LYNQ_LLM_CONCURRENCY": "5",
                "LYNQ_INTERNAL_TOKEN": "configured",
            }
        )

        self.assertEqual(settings.jobs_per_category, 3)
        self.assertEqual(settings.sources, ["computrabajo"])
        self.assertEqual(settings.llm_concurrency, 5)
        self.assertEqual(settings.internal_token, "configured")

    def _settings(self, env):
        with patch.dict("os.environ", env, clear=True):
            return get_settings()


if __name__ == "__main__":
    unittest.main()
