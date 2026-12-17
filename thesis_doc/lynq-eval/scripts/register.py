"""Register the evaluation's CANDIDATE accounts — one per resume — and store their sessions.

Run it yourself, in your own terminal: the password is read with hidden input
(twice) and never written anywhere. Each account follows the app's own
candidate sign-up — the lynq-iam identity first, then the app-backend profile —
and is then signed in so its session can be stored like scripts/login.py does.

By default it registers one account for every resume in data/cvs/ that has no
session yet, asking once for what they share:

- a username prefix: the accounts become <prefix>cv01, <prefix>cv02, ...
- an email you control: the accounts use its +alias, you+cv01@gmail.com, ...
- a birth date and a password, the same for every account.

The profile's full name is the resume code (CV01), never the person's name.

    python3 scripts/register.py                 # every resume still without an account
    python3 scripts/register.py --profile CV03  # just one
    python3 scripts/register.py --single        # one account with no resume (default session)
"""

from __future__ import annotations

import argparse
import getpass
import sys
import uuid
from pathlib import Path

import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lynq_eval import store  # noqa: E402
from lynq_eval.client import DEFAULT_BASE_URL, REFRESH_COOKIE, save_session, session_path  # noqa: E402

_TIMEOUT_S = 30
_MAX_USERNAME = 20


class RegistrationError(RuntimeError):
    pass


def _check(step: str, response: requests.Response) -> None:
    if response.ok:
        return
    try:
        reason = response.json().get("reason")
    except ValueError:
        reason = None
    raise RegistrationError(f"{step} failed (HTTP {response.status_code}): {reason or 'no reason given'}")


def alias(email: str, tag: str) -> str:
    """you@gmail.com -> you+cv01@gmail.com (an existing +alias is replaced)."""
    local, _, domain = email.partition("@")
    return f"{local.split('+')[0]}+{tag}@{domain}"


def register(base_url: str, username: str, email: str, full_name: str, birth_date: str,
             password: str) -> dict[str, str]:
    """Sign up one candidate and return its session."""
    headers = {"Content-Type": "application/json", "lynq-request-uuid": str(uuid.uuid4())}

    registered = requests.post(
        f"{base_url}/auth/register", headers=headers, timeout=_TIMEOUT_S,
        json={"username": username, "email": email, "password": password, "role": "R_CANDIDATE"},
    )
    _check("Registration", registered)
    access_token = registered.json()["data"]["accessToken"]

    profile = requests.post(
        f"{base_url}/user", timeout=_TIMEOUT_S,
        headers={**headers, "Authorization": f"Bearer {access_token}"},
        json={"fullName": full_name, "birthDate": birth_date},
    )
    _check("Profile creation", profile)

    login = requests.post(
        f"{base_url}/auth/login/email", params={"remember": "true"}, timeout=_TIMEOUT_S,
        headers={"Content-Type": "application/json", "lynq-request-uuid": str(uuid.uuid4())},
        json={"email": email, "password": password},
    )
    _check("Sign-in after registration", login)
    refresh_cookie = login.cookies.get(REFRESH_COOKIE)
    if not refresh_cookie:
        raise RegistrationError("Signed in but no refresh cookie came back.")

    return {
        "base_url": base_url,
        "access_token": login.json()["data"]["accessToken"],
        "refresh_cookie": refresh_cookie,
    }


def pending_profiles(args: argparse.Namespace) -> list[str | None]:
    if args.single:
        return [None]
    if args.profile:
        return [args.profile]
    codes = [pdf.stem for pdf in sorted(store.CVS_DIR.glob("*.pdf"))]
    if not codes:
        raise SystemExit(f"No resumes in {store.CVS_DIR}.")
    return [code for code in codes if not session_path(code).exists()]


def read_password() -> str:
    password = getpass.getpass("Password (min 8 chars, same for every account): ")
    if len(password) < 8:
        raise SystemExit("The password needs at least 8 characters.")
    if password != getpass.getpass("Repeat password: "):
        raise SystemExit("Passwords do not match.")
    return password


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--profile", help="register only this resume code (e.g. CV01)")
    parser.add_argument("--single", action="store_true",
                        help="one account not tied to a resume, stored as the default session")
    args = parser.parse_args()

    profiles = pending_profiles(args)
    if not profiles:
        print("Every resume already has an account. Nothing to do.")
        return
    print(f"Accounts to create: {', '.join(p or 'default' for p in profiles)}")

    if args.single:
        usernames = {None: input("Username (3-20 chars): ").strip()}
        email = input("Email (one you control): ").strip()
        emails = {None: email}
        full_names = {None: input("Full name shown on the profile: ").strip()}
    else:
        prefix = input("Username prefix (accounts become <prefix>cv01, ...): ").strip()
        email = input("Your email (accounts use its +alias, you+cv01@...): ").strip()
        usernames = {p: f"{prefix}{p.lower()}" for p in profiles}
        too_long = [u for u in usernames.values() if not 3 <= len(u) <= _MAX_USERNAME]
        if too_long:
            raise SystemExit(f"Usernames must be 3-{_MAX_USERNAME} chars; shorten the prefix: {too_long}")
        emails = {p: alias(email, p.lower()) for p in profiles}
        full_names = {p: p for p in profiles}
    if "@" not in email:
        raise SystemExit("That email has no @.")
    birth_date = input("Birth date (yyyy-mm-dd): ").strip()
    password = read_password()

    failed = []
    for profile in profiles:
        label = profile or "default"
        try:
            session = register(args.base_url, usernames[profile], emails[profile],
                               full_names[profile], birth_date, password)
        except (RegistrationError, requests.RequestException) as error:
            print(f"[{label}] {usernames[profile]} <{emails[profile]}>: {error}")
            failed.append(label)
            continue
        target = session_path(profile)
        save_session(session, target)
        print(f"[{label}] {usernames[profile]} <{emails[profile]}> created; session in {target}")
    del password

    if failed:
        raise SystemExit(f"Not created: {', '.join(failed)}. Run the script again to retry only those.")


if __name__ == "__main__":
    main()
