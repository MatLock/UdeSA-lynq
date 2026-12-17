"""Re-extract every sampled posting's skills and tags several times.

Run 0 is what the platform stored at ingestion (data/jobs.jsonl); runs 1..N
call /skill-enhance again on the same title and description. Resumable: runs
already in data/runs/jobs.jsonl are skipped.

    python3 scripts/extract_jobs.py --runs 5
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lynq_eval import store  # noqa: E402
from lynq_eval.client import LynqClient, LynqError  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--runs", type=int, default=5, help="fresh extractions per posting")
    args = parser.parse_args()

    jobs = list(store.read_jsonl(store.JOBS))
    if not jobs:
        raise SystemExit("No postings yet: run scripts/fetch_jobs.py first.")
    done = {(row["jobId"], row["run"]) for row in store.read_jsonl(store.JOB_RUNS)}

    stored = [{"jobId": job["jobId"], "run": 0, "source": "stored",
               "skills": job["skills"] or [], "similarity_tags": job["similarityTags"] or []}
              for job in jobs if (job["jobId"], 0) not in done]
    store.append_jsonl(store.JOB_RUNS, stored)

    client = LynqClient()
    pending = [(job, run) for job in jobs for run in range(1, args.runs + 1)
               if (job["jobId"], run) not in done]
    print(f"{len(pending)} extractions to run (~{len(pending) * 7 // 60 + 1} min at the rate limit)")

    for index, (job, run) in enumerate(pending, start=1):
        started = time.monotonic()
        try:
            result = client.skill_enhance(job["title"], job["description"], job["workType"] or "IN_OFFICE")
        except LynqError as error:
            print(f"[{index}/{len(pending)}] {job['jobId']} run {run}: {error}")
            continue
        store.append_jsonl(store.JOB_RUNS, [{
            "jobId": job["jobId"], "run": run, "source": "skill-enhance",
            "skills": result.get("skills", []),
            "similarity_tags": result.get("similarity_tags", []),
            "latency_s": round(time.monotonic() - started, 2),
        }])
        print(f"[{index}/{len(pending)}] {job['jobId']} run {run}: "
              f"{len(result.get('skills', []))} skills, {len(result.get('similarity_tags', []))} tags")


if __name__ == "__main__":
    main()
