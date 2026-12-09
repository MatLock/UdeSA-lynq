from __future__ import annotations

import unittest
from pathlib import Path

from scraper.categories import (
    ADMINISTRACION,
    CONTABILIDAD,
    KEYWORD_CATEGORIES,
    KNOWN_CATEGORIES,
    RECURSOS_HUMANOS,
    TECNOLOGIA,
    bumeran_category,
    computrabajo_category,
    keyword_for,
)


class BumeranCategoryTest(unittest.TestCase):

    def test_every_known_category_maps_to_a_real_area(self):
        for category in KNOWN_CATEGORIES:
            self.assertIsNotNone(bumeran_category(category).area, category)

    def test_tecnologia_maps_to_the_technology_area_without_a_query(self):
        config = bumeran_category(TECNOLOGIA)
        self.assertEqual(config.area, "tecnologia-sistemas-y-telecomunicaciones")
        self.assertEqual(config.query, "")

    def test_administracion_and_contabilidad_share_an_area_but_differ_by_query(self):
        administracion = bumeran_category(ADMINISTRACION)
        contabilidad = bumeran_category(CONTABILIDAD)
        self.assertEqual(administracion.area, contabilidad.area)
        self.assertNotEqual(administracion.query, contabilidad.query)
        self.assertTrue(administracion.query)
        self.assertTrue(contabilidad.query)

    def test_recursos_humanos_as_configured_maps_to_the_hr_area(self):
        self.assertEqual(
            bumeran_category("RECURSOS HUMANOS").area, "recursos-humanos-y-capacitacion"
        )

    def test_unknown_category_falls_back_to_a_keyword_query(self):
        config = bumeran_category("LOGISTICA")
        self.assertIsNone(config.area)
        self.assertEqual(config.query, "logistica")


class ComputrabajoCategoryTest(unittest.TestCase):

    def test_every_known_category_maps_to_a_slug(self):
        for category in KNOWN_CATEGORIES:
            self.assertTrue(computrabajo_category(category).slug, category)

    def test_tecnologia_uses_the_sistemas_slug(self):
        self.assertEqual(computrabajo_category(TECNOLOGIA).slug, "sistemas")

    def test_recursos_humanos_slug_is_hyphenated(self):
        self.assertEqual(computrabajo_category(RECURSOS_HUMANOS).slug, "recursos-humanos")

    def test_unknown_category_falls_back_to_a_hyphenated_keyword(self):
        self.assertEqual(computrabajo_category("COMERCIO_EXTERIOR").slug, "comercio-exterior")


class KeywordForTest(unittest.TestCase):

    def test_unknown_category_becomes_lowercase_words(self):
        self.assertEqual(keyword_for("ATENCION_AL_CLIENTE"), "atencion al cliente")

    def test_keyword_category_searches_how_postings_are_titled(self):
        # "ABOGACIA" as a literal keyword finds few postings; they say "abogado".
        self.assertEqual(keyword_for("ABOGACIA"), "abogado")
        self.assertEqual(keyword_for("CALIDAD"), "control de calidad")


class KeywordCategoryTest(unittest.TestCase):

    def test_keyword_categories_never_filter_by_a_bumeran_area(self):
        # An area id that does not exist returns nothing; a keyword always searches.
        for category, keyword in KEYWORD_CATEGORIES.items():
            with self.subTest(category=category):
                config = bumeran_category(category)
                self.assertIsNone(config.area)
                self.assertEqual(config.query, keyword)

    def test_keyword_categories_search_computrabajo_by_the_hyphenated_keyword(self):
        self.assertEqual(computrabajo_category("CALIDAD").slug, "control-de-calidad")
        self.assertEqual(computrabajo_category("MARKETING").slug, "marketing")

    def test_keyword_categories_do_not_overlap_the_area_categories(self):
        self.assertFalse(set(KEYWORD_CATEGORIES) & set(KNOWN_CATEGORIES))

    def test_every_keyword_category_is_scraped_in_production(self):
        values = Path(__file__).resolve().parents[2] / "infrastructure" / "helm" / "values"
        prod = (values / "k8s_values-prod.yaml").read_text(encoding="utf-8")
        configured = next(line for line in prod.splitlines() if "FEEDER_CATEGORIES" in line)
        for category in KEYWORD_CATEGORIES:
            with self.subTest(category=category):
                self.assertIn(category, configured)


if __name__ == "__main__":
    unittest.main()
