"""Agreement of every score variant with the human labels.

Reads the filled sheets (data/labels/sheet_*.csv), the pair key
(data/labels/pairs.csv) and the extraction runs. The final label of a pair is
the mean of the annotators' ``match``, or the adjudicated one when
data/labels/adjudicated.csv (pair_id,match) lists it.

Every metric is computed once per extraction run r (posting run r against
resume run r) and reported as the mean over runs, so the LLM's variance is part
of the result instead of hidden by one lucky draw. The headline comparison is
per-posting NDCG@k of each variant against ``literal``, with a bootstrap
interval over postings and a paired sign-flip test.

The weighted variant's alpha is chosen by leave-one-posting-out: the posting
being scored never takes part in choosing it.

    python3 scripts/analyze.py --k 5
"""

from __future__ import annotations

import argparse
import csv
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lynq_eval import metrics, score, store  # noqa: E402

ALPHAS = [i / 10 for i in range(11)]


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def load_labels(sheets: list[Path] | None = None) -> tuple[dict[str, float], dict[str, bool], float | None, list[str]]:
    sheets = sheets or sorted(store.LABELS_DIR.glob("sheet_*.csv"))
    if len(sheets) < 1:
        raise SystemExit("No filled sheets in data/labels/.")
    by_pair: dict[str, list[dict]] = defaultdict(list)
    for sheet in sheets:
        for row in read_csv(sheet):
            if row["match"].strip():
                by_pair[row["pair_id"]].append(row)

    final = {pid: statistics.fmean(int(r["match"]) for r in rows) for pid, rows in by_pair.items()}
    adjudicated = store.LABELS_DIR / "adjudicated.csv"
    if adjudicated.exists():
        final.update({row["pair_id"]: float(row["match"]) for row in read_csv(adjudicated)})
    interview = {pid: all(r["entrevista"].strip().lower() == "si" for r in rows)
                 for pid, rows in by_pair.items()}

    kappa = None
    if len(sheets) == 2:
        both = [rows for rows in by_pair.values() if len(rows) == 2]
        kappa = metrics.quadratic_weighted_kappa([int(r[0]["match"]) for r in both],
                                                 [int(r[1]["match"]) for r in both])
    return final, interview, kappa, [s.stem for s in sheets]


def intra_annotator_kappas() -> dict[str, tuple[float | None, int]]:
    """Kappa between each annotator's sheet and their blind retest of a subset."""
    kappas = {}
    for retest in sorted(store.LABELS_DIR.glob("retest_*.csv")):
        annotator = retest.stem.removeprefix("retest_")
        sheet = store.LABELS_DIR / f"sheet_{annotator}.csv"
        if not sheet.exists():
            continue
        first = {r["pair_id"]: r["match"] for r in read_csv(sheet) if r["match"].strip()}
        second = {r["pair_id"]: r["match"] for r in read_csv(retest) if r["match"].strip()}
        common = sorted(set(first) & set(second))
        if common:
            kappas[annotator] = (metrics.quadratic_weighted_kappa(
                [int(first[p]) for p in common], [int(second[p]) for p in common]), len(common))
    return kappas


def variants_for(alpha: float | None = None) -> dict:
    variants = dict(score.VARIANTS)
    if alpha is not None:
        variants["weighted"] = score.weighted(alpha)
    return variants


def scores_for_run(pairs, job_runs, cv_runs, run, variant) -> dict[str, float] | None:
    out = {}
    for pid, job_id, cv_id in pairs:
        job = job_runs.get(job_id, {}).get(run)
        cv = cv_runs.get(cv_id, {}).get(run)
        if job is None or cv is None:
            return None
        out[pid] = variant(job["skills"], job["similarity_tags"], cv["skills"], cv["similarity_tags"])
    return out


def per_job(metric, pairs_by_job, scored, labels) -> dict[str, float]:
    values = {}
    for job_id, pids in pairs_by_job.items():
        pids = [p for p in pids if p in labels]
        value = metric([scored[p] for p in pids], [labels[p] for p in pids])
        if value is not None:
            values[job_id] = value
    return values


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--k", type=int, default=5)
    parser.add_argument("--baseline", default="literal", choices=sorted(score.VARIANTS),
                        help="variant every other one is compared against")
    parser.add_argument("--subset", type=Path, help="pairs CSV restricting the analysis (e.g. one batch)")
    parser.add_argument("--exclude-postings", nargs="*", default=[], metavar="CODE",
                        help="posting codes (A14, ...) left out, as in the sheet's 'aviso' column")
    parser.add_argument("--labels", type=Path, help="one sheet to read labels from, instead of every sheet_*.csv")
    parser.add_argument("--out", default="agreement", help="results file name, without extension")
    args = parser.parse_args()

    labels, interview, kappa, annotators = load_labels([args.labels] if args.labels else None)
    sheet_rows = read_csv(args.labels or store.LABELS_DIR / "sheet_A.csv")
    excluded = {r["pair_id"] for r in sheet_rows if r["aviso"] in set(args.exclude_postings)}
    keep = {r["pair_id"] for r in read_csv(args.subset)} if args.subset else None
    pairs = [(r["pair_id"], r["jobId"], r["cvId"]) for r in read_csv(store.LABELS_DIR / "pairs.csv")
             if r["pair_id"] in labels and r["pair_id"] not in excluded and (keep is None or r["pair_id"] in keep)]
    pairs_by_job: dict[str, list[str]] = defaultdict(list)
    for pid, job_id, _ in pairs:
        pairs_by_job[job_id].append(pid)

    job_runs = {j: {r["run"]: r for r in rs} for j, rs in store.runs_by_id(store.JOB_RUNS, "jobId").items()}
    cv_runs = {c: {r["run"]: r for r in rs} for c, rs in store.runs_by_id(store.CV_RUNS, "cvId").items()}
    runs = sorted({r for rs in cv_runs.values() for r in rs} & {r for rs in job_runs.values() for r in rs} - {0})
    runs = [r for r in runs if scores_for_run(pairs, job_runs, cv_runs, r, score.literal) is not None]
    if not runs:
        raise SystemExit("No extraction run covers every labelled pair.")

    ndcg = lambda s, l: metrics.ndcg_at_k(s, l, args.k)  # noqa: E731
    ndcg_all = lambda s, l: metrics.ndcg_at_k(s, l, len(s))  # noqa: E731

    # Per-posting NDCG@k averaged over runs, for every alpha (for the weighted variant's selection).
    def run_averaged_ndcg(variant) -> dict[str, float]:
        acc: dict[str, list[float]] = defaultdict(list)
        for run in runs:
            for job_id, value in per_job(ndcg, pairs_by_job, scores_for_run(pairs, job_runs, cv_runs, run, variant), labels).items():
                acc[job_id].append(value)
        return {job_id: statistics.fmean(values) for job_id, values in acc.items()}

    by_alpha = {alpha: run_averaged_ndcg(score.weighted(alpha)) for alpha in ALPHAS}
    loo_weighted, chosen = {}, []
    for job_id in pairs_by_job:
        others = lambda a: statistics.fmean(v for j, v in by_alpha[a].items() if j != job_id)  # noqa: E731
        best = max(ALPHAS, key=others)
        chosen.append(best)
        if job_id in by_alpha[best]:
            loo_weighted[job_id] = by_alpha[best][job_id]

    per_variant: dict[str, dict[str, float]] = {name: run_averaged_ndcg(v) for name, v in score.VARIANTS.items()}
    per_variant["weighted (LOO)"] = loo_weighted

    lines = ["# Agreement with human labels", "",
             f"- Annotators: {', '.join(annotators)}. Labelled pairs: {len(pairs)}. Postings: {len(pairs_by_job)}. "
             f"Extraction runs: {len(runs)}.",
             f"- Inter-annotator quadratic weighted kappa: {kappa:.2f}." if kappa is not None else
             "- Inter-annotator kappa: needs exactly two sheets.",
             *[f"- Intra-annotator kappa ({name}, blind retest of {n} pairs): "
               f"{'—' if k is None else f'{k:.2f}'}." for name, (k, n) in intra_annotator_kappas().items()],
             f"- Weighted variant: alpha chosen per held-out posting, values {sorted(set(chosen))}.", "",
             f"| variant | NDCG@{args.k} | NDCG (all) | Kendall τ-b | Spearman | AUC interview | SD of NDCG@{args.k} across runs |",
             "|---|---|---|---|---|---|---|"]

    for name, variant in variants_for().items():
        per_run = defaultdict(list)
        for run in runs:
            scored = scores_for_run(pairs, job_runs, cv_runs, run, variant)
            per_run["ndcg"].append(statistics.fmean(per_job(ndcg, pairs_by_job, scored, labels).values()))
            per_run["ndcg_all"].append(statistics.fmean(per_job(ndcg_all, pairs_by_job, scored, labels).values()))
            for key, fn in (("tau", metrics.kendall_tau_b), ("rho", metrics.spearman)):
                values = per_job(fn, pairs_by_job, scored, labels).values()
                per_run[key].append(statistics.fmean(values) if values else float("nan"))
            pids = [p for p, _, _ in pairs]
            per_run["auc"].append(metrics.auc([scored[p] for p in pids], [interview[p] for p in pids]) or float("nan"))
        m = {key: statistics.fmean(values) for key, values in per_run.items()}
        spread = statistics.pstdev(per_run["ndcg"]) if len(runs) > 1 else 0.0
        lines.append(f"| {name} | {m['ndcg']:.3f} | {m['ndcg_all']:.3f} | {m['tau']:.3f} | {m['rho']:.3f} "
                     f"| {m['auc']:.3f} | {spread:.3f} |")
    lines.append(f"| weighted (LOO) | {statistics.fmean(loo_weighted.values()):.3f} | | | | | |")

    lines += ["", f"## Difference in NDCG@{args.k} against `{args.baseline}` (per posting, run-averaged)", "",
              "| variant | mean Δ | 95 % CI (bootstrap over postings) | p (sign-flip) "
              "| won / tied / lost | p (sign test, two-sided) | p (sign test, one-sided) |",
              "|---|---|---|---|---|---|---|"]
    for name, values in per_variant.items():
        if name == args.baseline:
            continue
        common = sorted(set(values) & set(per_variant[args.baseline]))
        diffs = [values[j] - per_variant[args.baseline][j] for j in common]
        low, high = metrics.bootstrap_ci(diffs)
        won, tied, lost, p_two, p_one = metrics.sign_test(diffs)
        lines.append(f"| {name} | {statistics.fmean(diffs):+.3f} | [{low:+.3f}, {high:+.3f}] "
                     f"| {metrics.paired_permutation_p(diffs):.3f} | {won} / {tied} / {lost} | {p_two:.3f} | {p_one:.3f} |")

    store.RESULTS.mkdir(parents=True, exist_ok=True)
    out = store.RESULTS / f"{args.out}.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if args.out == "agreement":
        write_error_analysis(pairs, job_runs, cv_runs, runs[0], labels)
    print("\n".join(lines))
    print(f"\n-> {out}")


def write_error_analysis(pairs, job_runs, cv_runs, run, labels) -> None:
    """One row per pair: where the tags moved the score, and what the humans said."""
    sheets = {}
    for sheet in sorted(store.LABELS_DIR.glob("sheet_*.csv")):
        for row in read_csv(sheet):
            sheets.setdefault(row["pair_id"], []).append(row)
    with (store.RESULTS / "errors.csv").open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["pair_id", "label", "literal", "production", "tag_boost",
                         "matched_job_tags", "human_equivalents", "notes"])
        for pid, job_id, cv_id in pairs:
            job, cv = job_runs[job_id][run], cv_runs[cv_id][run]
            args = (job["skills"], job["similarity_tags"], cv["skills"], cv["similarity_tags"])
            lit, prod = score.literal(*args), score.production(*args)
            matched = sorted(score.normalize(job["similarity_tags"]) & score.normalize(cv["skills"], cv["similarity_tags"]))
            rows = sheets.get(pid, [])
            writer.writerow([pid, f"{labels[pid]:.1f}", lit, prod, prod - lit, "; ".join(matched),
                             " | ".join(r["por_equivalente"] for r in rows),
                             " | ".join(r["nota"] for r in rows if r["nota"])])


if __name__ == "__main__":
    main()
