from __future__ import annotations

from typing import Optional

from pydantic import BaseModel

ADMINISTRACION = "ADMINISTRACION"
TECNOLOGIA = "TECNOLOGIA"
CONTABILIDAD = "CONTABILIDAD"
RECURSOS_HUMANOS = "RECURSOS HUMANOS"

BUMERAN = "bumeran"
COMPUTRABAJO = "computrabajo"


class BumeranCategory(BaseModel):
    area: Optional[str] = None
    query: str = ""


class ComputrabajoCategory(BaseModel):
    slug: str


BUMERAN_CATEGORIES: dict[str, BumeranCategory] = {
    ADMINISTRACION: BumeranCategory(
        area="administracion-contabilidad-y-finanzas", query="administracion"
    ),
    TECNOLOGIA: BumeranCategory(area="tecnologia-sistemas-y-telecomunicaciones"),
    CONTABILIDAD: BumeranCategory(
        area="administracion-contabilidad-y-finanzas", query="contabilidad"
    ),
    RECURSOS_HUMANOS: BumeranCategory(area="recursos-humanos-y-capacitacion"),
}

COMPUTRABAJO_CATEGORIES: dict[str, ComputrabajoCategory] = {
    ADMINISTRACION: ComputrabajoCategory(slug="administracion"),
    TECNOLOGIA: ComputrabajoCategory(slug="sistemas"),
    CONTABILIDAD: ComputrabajoCategory(slug="contabilidad"),
    RECURSOS_HUMANOS: ComputrabajoCategory(slug="recursos-humanos"),
}

KEYWORD_FALLBACK: dict[str, str] = {
    ADMINISTRACION: "administracion",
    TECNOLOGIA: "sistemas",
    CONTABILIDAD: "contabilidad",
    RECURSOS_HUMANOS: "recursos humanos",
}

KNOWN_CATEGORIES = tuple(KEYWORD_FALLBACK)

# Categories searched by keyword on both sites, with no Bumeran area filter: an
# area id that does not exist would silently return no postings, while a keyword
# search always does. The keyword is chosen so it matches how postings in that
# field are titled ("abogado", not the configured name "ABOGACIA"). They widen the
# feed beyond administration and technology so candidates from communication,
# law, marketing, quality and engineering have postings to be matched against.
KEYWORD_CATEGORIES: dict[str, str] = {
    "ABOGACIA": "abogado",
    "COMUNICACION": "comunicacion",
    "MARKETING": "marketing",
    "ECOMMERCE": "ecommerce",
    "CALIDAD": "control de calidad",
    "INGENIERIA": "ingeniero",
    "PETROLEO": "petroleo",
}


def keyword_for(category: str) -> str:
    if category in KEYWORD_FALLBACK:
        return KEYWORD_FALLBACK[category]
    if category in KEYWORD_CATEGORIES:
        return KEYWORD_CATEGORIES[category]
    return category.replace("_", " ").lower()


def bumeran_category(category: str) -> BumeranCategory:
    known = BUMERAN_CATEGORIES.get(category)
    if known is not None:
        return known
    return BumeranCategory(query=keyword_for(category))


def computrabajo_category(category: str) -> ComputrabajoCategory:
    known = COMPUTRABAJO_CATEGORIES.get(category)
    if known is not None:
        return known
    return ComputrabajoCategory(slug=keyword_for(category).replace(" ", "-"))
