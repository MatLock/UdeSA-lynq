"""Import each participant's resume into its own account and extract its skills and tags.

Input: data/cvs/<CODE>.pdf, named by the code in the consent registry (CV01, ...),
and one CANDIDATE account per code, registered with
``scripts/register.py --profile <CODE>``. Every resume needs its own account:
the import stores the resume and adds its skills and tags to the candidate's
profile, so two resumes in one account would merge into one candidate.

Per resume:

1. Upload and import once, the way the platform's "import document" does. The
   structured resume is cached in data/cvs/parsed/<CODE>.json with its contact
   data removed (name, email, phone, location, links).
2. Record the LyNQ score the platform itself shows this account for every
   sampled posting (data/runs/deployed_scores.jsonl): a check of the Python
   port against production.
3. Call /resume/skill-extraction N times on the stripped resume.

On the import path the candidate's skills are the parsed resume's technical
and tool skills, and the tags come from one skill extraction; that is the
vocabulary recorded per run. Resumable.

    python3 scripts/extract_cvs.py --runs 5
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lynq_eval import store  # noqa: E402
from lynq_eval.client import LynqClient, LynqError, session_path  # noqa: E402

_CONTACT_FIELDS = ("full_name", "email", "phone", "location", "links")
DEPLOYED_SCORES = store.DATA / "runs" / "deployed_scores.jsonl"


def strip_contact_data(resume: dict) -> dict:
    """Drop the fields that identify the person; keep the headline, which is professional."""
    personal = dict(resume.get("personal_info") or {})
    for field in _CONTACT_FIELDS:
        personal.pop(field, None)
    return {**resume, "personal_info": personal}


def resume_skills(resume: dict) -> list[str]:
    """What the platform stores as the candidate's skills: technical + tools, never soft."""
    buckets = resume.get("skills") or {}
    return list(buckets.get("technical") or []) + list(buckets.get("tools") or [])


def imported_resume(client: LynqClient, pdf: Path, language: str) -> dict:
    cached = store.PARSED_CVS / f"{pdf.stem}.json"
    if cached.exists():
        return json.loads(cached.read_text(encoding="utf-8"))
    file_id = client.upload_resume(pdf)
    stored = client.import_resume(file_id, language)
    resume = strip_contact_data(stored["resume"])
    cached.parent.mkdir(parents=True, exist_ok=True)
    cached.write_text(json.dumps(resume, ensure_ascii=False, indent=2), encoding="utf-8")
    return resume


def record_deployed_scores(client: LynqClient, cv_id: str) -> None:
    done = {(r["cvId"], r["jobId"]) for r in store.read_jsonl(DEPLOYED_SCORES)}
    rows = []
    for job in store.read_jsonl(store.JOBS):
        if (cv_id, job["jobId"]) in done:
            continue
        try:
            details = client.job_details(job["jobId"])
        except LynqError as error:
            print(f"{cv_id} / {job['jobId']}: details failed, {error}")
            continue
        rows.append({"cvId": cv_id, "jobId": job["jobId"], "lynqScore": details.get("lynqScore")})
    store.append_jsonl(DEPLOYED_SCORES, rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--language", default="ES", help="fallback language of the resumes")
    args = parser.parse_args()

    pdfs = sorted(store.CVS_DIR.glob("*.pdf"))
    if not pdfs:
        raise SystemExit(f"No resumes in {store.CVS_DIR}.")
    done = {(row["cvId"], row["run"]) for row in store.read_jsonl(store.CV_RUNS)}

    for pdf in pdfs:
        code = pdf.stem
        if not session_path(code).exists():
            print(f"{code}: no account yet — run scripts/register.py --profile {code}. Skipped.")
            continue
        client = LynqClient(session_path(code))
        try:
            resume = imported_resume(client, pdf, args.language)
        except LynqError as error:
            print(f"{code}: import failed, {error}")
            continue
        record_deployed_scores(client, code)

        for run in range(1, args.runs + 1):
            if (code, run) in done:
                continue
            started = time.monotonic()
            try:
                result = client.skill_extraction(resume, args.language.lower())
            except LynqError as error:
                print(f"{code} run {run}: {error}")
                continue
            store.append_jsonl(store.CV_RUNS, [{
                "cvId": code, "run": run,
                "skills": resume_skills(resume),
                "extracted_skills": result.get("skills", []) + result.get("tools", []),
                "soft": result.get("soft", []),
                "similarity_tags": result.get("similarity_tags", []),
                "latency_s": round(time.monotonic() - started, 2),
            }])
            print(f"{code} run {run}: {len(result.get('similarity_tags', []))} tags")


if __name__ == "__main__":
    main()
