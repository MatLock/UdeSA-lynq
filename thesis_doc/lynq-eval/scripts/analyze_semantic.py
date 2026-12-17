"""Semantic variants of the LyNQ score against the human labels.

For every pair and extraction run it computes, once, the best similarity of each
posting term to the resume's terms (lynq_eval.semantic), and then scores three
semantic variants at every threshold of a grid:

- ``literal_sem``     posting skills against resume skills
- ``tags_only_sem``   posting tags against resume tags
- ``production_sem``  the platform's formula (best of skill and tag coverage over
                      the resume's skills and tags together), matching by meaning

The threshold is never tuned on the posting being scored: it is chosen by
leave-one-posting-out on the other postings, as the weighted variant's alpha is.
The fixed-threshold grid is reported too, as exploration only.

Needs numpy (run it with an environment that has it) and Ollama serving the
embedding model at 127.0.0.1:11434.

    LYNQ_EVAL_DATA=$PWD/data/v2 ../../lynq-agent/.venv/bin/python scripts/analyze_semantic.py
"""

from __future__ import annotations

import argparse
import csv
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from lynq_eval import metrics, score, semantic, store  # noqa: E402
from analyze import load_labels, read_csv  # noqa: E402

THRESHOLDS = [round(0.50 + 0.05 * i, 2) for i in range(9)]  # 0.50 .. 0.90
SEMANTIC = ("literal_sem", "tags_only_sem", "production_sem")
EXACT = ("literal", "tags_only", "production")
AUC_THRESHOLD = 0.55  # the threshold of the gain-and-cost table in the report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--subset", type=Path, help="pairs CSV restricting the analysis (e.g. one batch)")
    args = parser.parse_args()

    labels, interview, _, _ = load_labels()
    pairs = [(r["pair_id"], r["jobId"], r["cvId"]) for r in read_csv(store.LABELS_DIR / "pairs.csv")
             if r["pair_id"] in labels]
    if args.subset:
        keep = {r["pair_id"] for r in read_csv(args.subset)}
        pairs = [p for p in pairs if p[0] in keep]
    by_job: dict[str, list[str]] = defaultdict(list)
    for pid, job, _ in pairs:
        by_job[job].append(pid)

    job_runs = {j: {r["run"]: r for r in rs} for j, rs in store.runs_by_id(store.JOB_RUNS, "jobId").items()}
    cv_runs = {c: {r["run"]: r for r in rs} for c, rs in store.runs_by_id(store.CV_RUNS, "cvId").items()}
    runs = [r for r in range(1, 6) if all(r in job_runs[j] and r in cv_runs[c] for _, j, c in pairs)]

    embeddings = semantic.Embeddings()
    terms = set()
    for _, job, cv in pairs:
        for run in runs:
            for side in (job_runs[job][run], cv_runs[cv][run]):
                terms.update(side["skills"] or [])
                terms.update(side["similarity_tags"] or [])
    added = embeddings.ensure(terms)
    print(f"{len(terms)} terms ({added} newly embedded with {semantic.MODEL})")

    # Best similarities per pair and run, computed once and reused for every threshold.
    best = {}
    for pid, job, cv in pairs:
        for run in runs:
            j, c = job_runs[job][run], cv_runs[cv][run]
            js, jt = semantic.unique_terms(j["skills"]), semantic.unique_terms(j["similarity_tags"])
            cs, ct = semantic.unique_terms(c["skills"]), semantic.unique_terms(c["similarity_tags"])
            vocabulary = semantic.unique_terms(cs + ct)
            best[(pid, run)] = {
                "literal_sem": [semantic.best_similarity(js, cs, embeddings)],
                "tags_only_sem": [semantic.best_similarity(jt, ct, embeddings)],
                "production_sem": [semantic.best_similarity(js, vocabulary, embeddings),
                                   semantic.best_similarity(jt, vocabulary, embeddings)],
            }

    def semantic_score(pid: str, run: int, variant: str, threshold: float) -> float:
        return max(semantic.coverage_at(b, threshold) for b in best[(pid, run)][variant])

    def exact_score(pid: str, job: str, cv: str, run: int, variant: str) -> float:
        j, c = job_runs[job][run], cv_runs[cv][run]
        return score.VARIANTS[variant](j["skills"], j["similarity_tags"], c["skills"], c["similarity_tags"])

    cv_of = {pid: cv for pid, _, cv in pairs}
    job_of = {pid: job for pid, job, _ in pairs}

    def per_job_metric(metric, scorer) -> dict[str, float]:
        """Run-averaged per-posting value of ``metric`` for a scorer(pid, run)."""
        out = {}
        for job, pids in by_job.items():
            values = [metric([scorer(p, run) for p in pids], [labels[p] for p in pids]) for run in runs]
            values = [v for v in values if v is not None]
            if values:
                out[job] = statistics.fmean(values)
        return out

    ndcg = lambda s, l: metrics.ndcg_at_k(s, l, args.k)  # noqa: E731
    exact_ndcg = {v: per_job_metric(ndcg, lambda p, r, v=v: exact_score(p, next(j for j, ps in by_job.items() if p in ps), cv_of[p], r, v))
                  for v in EXACT}
    grid = {(v, t): per_job_metric(ndcg, lambda p, r, v=v, t=t: semantic_score(p, r, v, t))
            for v in SEMANTIC for t in THRESHOLDS}

    # Leave-one-posting-out threshold per semantic variant.
    loo, chosen = {v: {} for v in SEMANTIC}, {v: [] for v in SEMANTIC}
    for v in SEMANTIC:
        for job in grid[(v, THRESHOLDS[0])]:
            def others(t):
                vals = [x for j, x in grid[(v, t)].items() if j != job]
                return statistics.fmean(vals) if vals else 0.0
            t_best = max(THRESHOLDS, key=others)
            chosen[v].append(t_best)
            loo[v][job] = grid[(v, t_best)][job]

    def compare(a: dict[str, float], b: dict[str, float]) -> str:
        common = sorted(set(a) & set(b))
        diffs = [a[j] - b[j] for j in common]
        low, high = metrics.bootstrap_ci(diffs)
        won, tied, lost, p_two, p_one = metrics.sign_test(diffs)
        return (f"{statistics.fmean(diffs):+.3f} | [{low:+.3f}, {high:+.3f}] | "
                f"{metrics.paired_permutation_p(diffs):.3f} | {won} / {tied} / {lost} | {p_two:.3f} | {p_one:.3f} "
                f"| {len(common)}")

    pids = [p for p, _, _ in pairs]

    def auc_per_run(scorer) -> float:
        """AUC against the interview answer, computed per run and averaged, as every other metric."""
        return statistics.fmean(metrics.auc([scorer(p, run) for p in pids], [interview[p] for p in pids])
                                for run in runs)

    lines = [f"# Semantic matching ({semantic.MODEL})", "",
             f"- Pairs: {len(pairs)}. Postings: {len(by_job)}. Runs: {len(runs)}. k = {args.k}.",
             *[f"- `{v}`: threshold chosen per held-out posting, values {sorted(set(chosen[v]))}." for v in SEMANTIC],
             "", f"| variant | NDCG@{args.k} |", "|---|---|"]
    for v in EXACT:
        lines.append(f"| {v} (exact text) | {statistics.fmean(exact_ndcg[v].values()):.3f} |")
    for v in SEMANTIC:
        lines.append(f"| {v} (LOO threshold) | {statistics.fmean(loo[v].values()):.3f} |")
    lines += ["", "| comparison | mean Δ | 95 % CI | p (sign-flip) | won / tied / lost | p (sign test, two-sided) "
              "| p (sign test, one-sided) | postings |", "|---|---|---|---|---|---|---|---|",
              f"| literal_sem vs literal | {compare(loo['literal_sem'], exact_ndcg['literal'])} |",
              f"| production_sem vs production | {compare(loo['production_sem'], exact_ndcg['production'])} |",
              f"| production_sem vs literal_sem | {compare(loo['production_sem'], loo['literal_sem'])} |",
              f"| production_sem vs literal | {compare(loo['production_sem'], exact_ndcg['literal'])} |",
              "", f"## Fixed thresholds (exploration, NDCG@{args.k})", "",
              "| threshold | " + " | ".join(SEMANTIC) + " |", "|---" * (len(SEMANTIC) + 1) + "|"]
    for t in THRESHOLDS:
        lines.append(f"| {t:.2f} | " + " | ".join(f"{statistics.fmean(grid[(v, t)].values()):.3f}" for v in SEMANTIC) + " |")
    lines += ["", f"## AUC against the interview answer (per run, averaged; semantic at {AUC_THRESHOLD})", "",
              "| variant | exact text | by meaning |", "|---|---|---|"]
    for exact, sem in zip(EXACT, SEMANTIC):
        lines.append(f"| {exact} | {auc_per_run(lambda p, r, v=exact: exact_score(p, job_of[p], cv_of[p], r, v)):.3f} "
                     f"| {auc_per_run(lambda p, r, v=sem: semantic_score(p, r, v, AUC_THRESHOLD)):.3f} |")

    store.RESULTS.mkdir(parents=True, exist_ok=True)
    name = f"semantic{'_' + args.subset.stem if args.subset else ''}.md"
    (store.RESULTS / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    print(f"\n-> {store.RESULTS / name}")


if __name__ == "__main__":
    main()
