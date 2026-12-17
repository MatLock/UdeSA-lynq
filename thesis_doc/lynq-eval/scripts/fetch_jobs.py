"""Sample job postings from the deployed feed into data/jobs.jsonl.

Each posting keeps the skills and similarity tags the platform stored when it
was ingested: that extraction is run 0 of the stability measurement.

    python3 scripts/fetch_jobs.py --sample 10 --seed 7
    python3 scripts/fetch_jobs.py --ids job-id-1 job-id-2      # hand-picked postings
"""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lynq_eval import store  # noqa: E402
from lynq_eval.client import LynqClient  # noqa: E402

_FIELDS = ("jobId", "title", "description", "workType", "jobPostSource", "createdOn",
           "skills", "similarityTags")


def fetch_feed(client: LynqClient, max_pages: int, filter_value: str | None) -> list[dict]:
    jobs, page = [], 0
    while page < max_pages:
        result = client.jobs(page=page, size=50, filter_value=filter_value)
        jobs.extend(result.get("content", []))
        if not result.get("hasNext"):
            break
        page += 1
    return jobs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sample", type=int, default=10)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--filter", dest="filter_value")
    parser.add_argument("--max-pages", type=int, default=10)
    parser.add_argument("--ids", nargs="*", help="keep exactly these job ids")
    args = parser.parse_args()

    client = LynqClient()
    feed = [job for job in fetch_feed(client, args.max_pages, args.filter_value)
            if (job.get("description") or "").strip() and job.get("skills")]

    if args.ids:
        wanted = set(args.ids)
        chosen = [job for job in feed if job["jobId"] in wanted]
        missing = wanted - {job["jobId"] for job in chosen}
        if missing:
            raise SystemExit(f"Not in the feed pages read: {sorted(missing)}")
    else:
        chosen = random.Random(args.seed).sample(feed, min(args.sample, len(feed)))

    store.write_jsonl(store.JOBS, ({k: job.get(k) for k in _FIELDS} for job in chosen))
    print(f"{len(chosen)} postings (of {len(feed)} usable in the feed) -> {store.JOBS}")


if __name__ == "__main__":
    main()
