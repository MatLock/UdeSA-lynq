"""Sign in to the deployed platform and store the session for the evaluation scripts.

Run it yourself, in your own terminal: the password is read with hidden input
and never written anywhere. What is stored, at mode 600, is the short-lived
access token and the refresh cookie, so the other scripts can renew the token
for 30 days without asking again.

The account must be a CANDIDATE: uploading and importing resumes is
candidate-only.

    python3 scripts/login.py [--base-url https://api.lynqoficial.com/lynq-bff]
"""

from __future__ import annotations

import argparse
import getpass
import sys
import uuid
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lynq_eval.client import DEFAULT_BASE_URL, REFRESH_COOKIE, save_session, session_path  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--profile", help="resume code (e.g. CV01): one account per resume")
    args = parser.parse_args()

    email = input("Email: ").strip()
    password = getpass.getpass("Password: ")

    response = requests.post(
        f"{args.base_url}/auth/login/email",
        params={"remember": "true"},
        headers={"Content-Type": "application/json", "lynq-request-uuid": str(uuid.uuid4())},
        json={"email": email, "password": password},
        timeout=30,
    )
    del password
    if not response.ok:
        raise SystemExit(f"Login failed (HTTP {response.status_code}).")

    refresh_cookie = response.cookies.get(REFRESH_COOKIE)
    if not refresh_cookie:
        raise SystemExit("Login succeeded but no refresh cookie came back.")

    target = session_path(args.profile)
    save_session({
        "base_url": args.base_url,
        "access_token": response.json()["data"]["accessToken"],
        "refresh_cookie": refresh_cookie,
    }, target)
    print(f"Session saved to {target} (mode 600).")


if __name__ == "__main__":
    main()
