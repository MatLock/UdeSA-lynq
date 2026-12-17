"""Thin client for the deployed platform, through lynq-bff.

The session (access token + refresh cookie) is written by ``scripts/login.py``,
which the user runs in their own terminal, and is read here from a file at mode
600. Tokens are never printed or logged.

The BFF rate-limits per user and tier: skill-enhance and skill-extraction share
the STANDARD bucket (10/min, 300/day in production) and the resume import sits
in HEAVY (10/min, 200/day). Every LLM-backed call is spaced to stay under the
per-minute limit, and a 429 waits for the bucket to refill.
"""

from __future__ import annotations

import json
import os
import stat
import time
import uuid
from pathlib import Path
from typing import Any

import requests

DEFAULT_BASE_URL = "https://api.lynqoficial.com/lynq-bff"
SESSION_DIR = Path(os.environ.get("LYNQ_EVAL_SESSION_DIR", Path.home() / ".config" / "lynq"))
SESSION_PATH = SESSION_DIR / "eval-session.json"
REFRESH_COOKIE = "lynq_refresh"


def session_path(profile: str | None = None) -> Path:
    """The default session, or one per resume code (``CV01``) — every resume needs its own
    candidate account, because importing a resume adds its skills and tags to the profile."""
    return SESSION_PATH if not profile else SESSION_DIR / f"eval-session-{profile}.json"

# 10 calls per minute per tier; one every 6.5 s leaves a margin.
_LLM_CALL_INTERVAL_S = 6.5
_RATE_LIMIT_WAIT_S = 65
_MAX_RATE_LIMIT_RETRIES = 3
_TIMEOUT_S = 180


class LynqError(RuntimeError):
    def __init__(self, status: int, reason: str | None):
        super().__init__(f"HTTP {status}: {reason}")
        self.status = status
        self.reason = reason


def save_session(session: dict[str, str], path: Path = SESSION_PATH) -> None:
    """Write the session at mode 600 inside a directory at mode 700."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.parent.chmod(stat.S_IRWXU)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, stat.S_IRUSR | stat.S_IWUSR)
    with os.fdopen(fd, "w") as handle:
        json.dump(session, handle)


def load_session(path: Path = SESSION_PATH) -> dict[str, str]:
    if not path.exists():
        raise SystemExit(f"No session at {path}. Run scripts/login.py first.")
    with path.open() as handle:
        return json.load(handle)


def _reason(response: requests.Response) -> str | None:
    try:
        return response.json().get("reason")
    except ValueError:
        return response.text[:200] or None


class LynqClient:

    def __init__(self, session_path: Path = SESSION_PATH):
        self._session_path = session_path
        self._session = load_session(session_path)
        self._base_url = self._session.get("base_url", DEFAULT_BASE_URL)
        self._http = requests.Session()
        self._last_llm_call = 0.0

    # -- plumbing ---------------------------------------------------------

    def _headers(self) -> dict[str, str]:
        return {
            "Content-Type": "application/json",
            "lynq-request-uuid": str(uuid.uuid4()),
            "Authorization": f"Bearer {self._session['access_token']}",
        }

    def _refresh(self) -> None:
        response = self._http.post(
            f"{self._base_url}/auth/refresh",
            headers={
                "lynq-request-uuid": str(uuid.uuid4()),
                "Cookie": f"{REFRESH_COOKIE}={self._session['refresh_cookie']}",
            },
            timeout=_TIMEOUT_S,
        )
        if not response.ok:
            raise SystemExit(
                f"Session refresh failed (HTTP {response.status_code}). "
                "Run scripts/login.py again."
            )
        self._session["access_token"] = response.json()["data"]["accessToken"]
        rotated = response.cookies.get(REFRESH_COOKIE)
        if rotated:
            self._session["refresh_cookie"] = rotated
        save_session(self._session, self._session_path)

    def _pace_llm_call(self) -> None:
        wait = _LLM_CALL_INTERVAL_S - (time.monotonic() - self._last_llm_call)
        if wait > 0:
            time.sleep(wait)
        self._last_llm_call = time.monotonic()

    def _call(self, method: str, path: str, *, llm: bool = False, **kwargs: Any) -> Any:
        refreshed = False
        rate_limited = 0
        while True:
            if llm:
                self._pace_llm_call()
            response = self._http.request(
                method, f"{self._base_url}{path}", headers=self._headers(),
                timeout=_TIMEOUT_S, **kwargs,
            )
            if response.status_code == 401 and not refreshed:
                self._refresh()
                refreshed = True
                continue
            if response.status_code == 429 and rate_limited < _MAX_RATE_LIMIT_RETRIES:
                rate_limited += 1
                time.sleep(_RATE_LIMIT_WAIT_S)
                continue
            if not response.ok:
                raise LynqError(response.status_code, _reason(response))
            return response.json().get("data")

    # -- endpoints --------------------------------------------------------

    def jobs(self, page: int = 0, size: int = 20, filter_value: str | None = None) -> dict:
        """One page of the job feed (``GET /job``), with skills and similarity tags."""
        params: dict[str, Any] = {"page": page, "size": size}
        if filter_value:
            params["filterValue"] = filter_value
        return self._call("GET", "/job", params=params)

    def skill_enhance(self, title: str, description: str, work_type: str) -> dict:
        """Extract a job posting's skills and similarity tags (``POST /skill-enhance``)."""
        return self._call(
            "POST", "/skill-enhance", llm=True,
            json={"title": title, "description": description, "work_type": work_type},
        )

    def upload_resume(self, pdf_path: Path) -> str:
        """Upload a resume document through a pre-signed URL; returns its file id."""
        target = self._call(
            "GET", "/user/generate-upload-resume", params={"file-name": pdf_path.name}
        )
        response = self._http.put(
            target["preSignedUrl"], data=pdf_path.read_bytes(),
            headers={"Content-Type": "application/pdf"}, timeout=_TIMEOUT_S,
        )
        if not response.ok:
            raise LynqError(response.status_code, "resume upload to storage failed")
        return target["fileId"]

    def import_resume(self, file_id: str, language: str = "ES") -> dict:
        """Import an uploaded document (``POST /resume/document/{id}/import``).

        Not read-only: lynq-bff parses the document, derives its similarity tags
        and stores it as one of the caller's resumes, which adds its technical
        and tool skills and its tags to the candidate's profile. Returns the
        stored resume (``GetUserResumeRestResponse``); the structured resume is
        under ``resume``.
        """
        return self._call(
            "POST", f"/resume/document/{file_id}/import", llm=True, params={"language": language}
        )

    def job_details(self, job_id: str) -> dict:
        """One posting as the caller sees it, including the LyNQ score the platform computes."""
        return self._call("GET", f"/job/{job_id}/details")

    def skill_extraction(self, resume: dict, language: str = "es") -> dict:
        """Extract a structured resume's skills, tools, soft skills and similarity tags."""
        return self._call(
            "POST", "/resume/skill-extraction", llm=True, params={"language": language}, json=resume
        )
