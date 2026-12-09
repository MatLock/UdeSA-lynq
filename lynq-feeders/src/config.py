from __future__ import annotations

import os

DEFAULT_CATEGORIES = "ADMINISTRACION,TECNOLOGIA,CONTABILIDAD,RECURSOS HUMANOS,JAVA,NODEJS,PYTHON,SCALA,BASE DE DATOS,ABOGACIA,COMUNICACION,MARKETING,ECOMMERCE,CALIDAD,INGENIERIA,PETROLEO"
DEFAULT_SOURCES = "bumeran,computrabajo"
DEFAULT_SYSTEM_USER_ID = "00000000-0000-0000-0000-00000000feed"
DEFAULT_INTERNAL_TOKEN = "local-internal-token-not-a-secret"


def _int(name: str, default: int) -> int:
    try:
        return int(os.getenv(name, str(default)))
    except ValueError:
        return default


def _float(name: str, default: float) -> float:
    try:
        return float(os.getenv(name, str(default)))
    except ValueError:
        return default


def _csv(name: str, default: str) -> list[str]:
    raw = os.getenv(name) or default
    return [token.strip() for token in raw.split(",") if token.strip()]


class Settings:

    def __init__(self) -> None:
        self.llm_url: str = os.getenv(
            "LYNQ_LLM_URL", "http://localhost:8084/lynq-llm"
        ).rstrip("/")
        self.backend_url: str = os.getenv(
            "LYNQ_BACKEND_URL", "http://localhost:8082/lynq-backend-app"
        ).rstrip("/")

        self.system_user_id: str = os.getenv(
            "LYNQ_FEEDERS_SYSTEM_USER_ID", DEFAULT_SYSTEM_USER_ID
        )
        self.internal_token: str = os.getenv(
            "LYNQ_INTERNAL_TOKEN", DEFAULT_INTERNAL_TOKEN
        )

        self.jobs_per_category: int = _int("FEEDER_JOBS_PER_CATEGORY", 10)
        self.categories: list[str] = _csv("FEEDER_CATEGORIES", DEFAULT_CATEGORIES)
        self.sources: list[str] = _csv("FEEDER_SOURCES", DEFAULT_SOURCES)

        self.http_timeout: float = _float("HTTP_TIMEOUT", 30.0)
        self.llm_timeout: float = _float("LYNQ_LLM_TIMEOUT", 300.0)
        self.llm_concurrency: int = _int("LYNQ_LLM_CONCURRENCY", 2)
        self.scrape_timeout: float = _float("SCRAPE_TIMEOUT", 25.0)

        self.verify_max_checks: int = _int("VERIFY_MAX_CHECKS", 40)
        self.verify_max_consecutive_failures: int = _int("VERIFY_MAX_CONSECUTIVE_FAILURES", 3)


def get_settings() -> Settings:
    return Settings()
