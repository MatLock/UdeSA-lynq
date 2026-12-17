"""Turn the annotation sheets into self-contained HTML pages for annotating offline.

Each page embeds its pairs (posting text and the stripped resume text), opens
from disk in any browser, keeps progress in the browser's local storage and
exports the labels as CSV ("Descargar mis notas"). Nothing leaves the machine.

Also builds a practice page with postings outside the evaluation set, for the
calibration round the rubric asks for.

    python3 scripts/build_annotation_app.py --out ~/Desktop/lynq-anotacion
"""

from __future__ import annotations

import argparse
import csv
import json
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from lynq_eval import store  # noqa: E402
from build_annotation_sheet import resume_text  # noqa: E402

TEMPLATE = Path(__file__).with_name("annotation_template.html")
PRACTICE_JOBS = 2
PRACTICE_PAIRS = 5


def page(title: str, sheet: str, pairs: list[dict]) -> str:
    payload = json.dumps(pairs, ensure_ascii=False).replace("</", "<\\/")
    return (TEMPLATE.read_text(encoding="utf-8")
            .replace("__TITLE__", title)
            .replace("__SHEET__", json.dumps(sheet))
            .replace("__PAIRS__", payload))


def sheet_pairs(name: str, folder: Path = store.LABELS_DIR, fixed_requirements: bool = False) -> list[dict]:
    """Pairs of a sheet; with ``fixed_requirements`` the sheet's lists are shown read-only."""
    with (folder / f"{name}.csv").open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    pairs = [{k: row[k] for k in ("pair_id", "aviso", "aviso_titulo", "aviso_descripcion", "cv", "cv_texto")}
             for row in rows]
    if fixed_requirements:
        for pair, row in zip(pairs, rows):
            pair["requisitos_fijos"] = row["requisitos_centrales"]
    return pairs


PRACTICE_USED = store.LABELS_DIR / "practice_used.json"
_TECH = ("desarrollador", "developer", "engineer", "programador", "datos", "data", "sistemas", "software", "devops", "qa")
_INDUSTRY = ("calidad", "laborator", "producci", "ingenier", "mantenimiento", "planta")


def practice_pairs(seed: int, round_: int, plan: list[tuple[str, list[str]]] | None = None) -> list[dict]:
    """Postings outside the evaluation set and outside earlier practice rounds.

    ``plan`` names the postings (by exact title) and the resumes for each; without
    it, one technical and one industrial posting are drawn at random against
    random resumes. The titles used are recorded in data/labels/practice_used.json
    so a later round never repeats them.
    """
    used = json.loads(PRACTICE_USED.read_text(encoding="utf-8")) if PRACTICE_USED.exists() else {}
    excluded = {job["title"] for job in store.read_jsonl(store.JOBS)}
    excluded |= {title for r, titles in used.items() if r != str(round_) for title in titles}
    feed = [job for job in store.read_jsonl(store.DATA / "feed_full.jsonl")
            if job["title"] not in excluded and len(job.get("description") or "") > 800]
    cvs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(store.PARSED_CVS.glob("*.json"))}
    rng = random.Random(seed * 100 + round_)

    if plan:
        by_title = {job["title"]: job for job in feed}
        missing = [title for title, _ in plan if title not in by_title]
        if missing:
            raise SystemExit(f"Not usable for practice (unknown, in the evaluation set or already practised): {missing}")
        chosen_plan = [(by_title[title], codes) for title, codes in plan]
    else:
        tech = [j for j in feed if any(k in j["title"].lower() for k in _TECH)]
        industry = [j for j in feed if j not in tech and any(k in j["title"].lower() for k in _INDUSTRY)]
        jobs = [rng.choice(tech), rng.choice(industry or [j for j in feed if j not in tech])][:PRACTICE_JOBS]
        codes = sorted(cvs)
        chosen_plan = [(job, rng.sample(codes, 3 if i == 0 else PRACTICE_PAIRS - 3)) for i, job in enumerate(jobs)]

    used[str(round_)] = [job["title"] for job, _ in chosen_plan]
    PRACTICE_USED.parent.mkdir(parents=True, exist_ok=True)
    PRACTICE_USED.write_text(json.dumps(used, ensure_ascii=False, indent=2), encoding="utf-8")
    pairs = []
    for index, (job, chosen) in enumerate(chosen_plan):
        for position, code in enumerate(chosen):
            pairs.append({
                "pair_id": f"PR{round_}-{len(pairs) + 1}", "aviso": f"PRACTICA{round_}.{index + 1}",
                "aviso_titulo": job["title"] if position == 0 else "",
                "aviso_descripcion": job["description"] if position == 0 else "",
                "cv": code, "cv_texto": resume_text(cvs[code]),
            })
    return pairs


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--annotator", default="A")
    parser.add_argument("--seed", type=int, default=23)
    parser.add_argument("--practice-round", type=int, default=1,
                        help="calibration round; each round gets new postings and its own saved state")
    parser.add_argument("--practice", nargs="*", default=[], metavar="TITLE::CV01,CV02",
                        help="hand-picked practice postings (exact title) and their resumes")
    parser.add_argument("--sheet-dir", type=Path, default=store.LABELS_DIR,
                        help="folder holding sheet_<annotator>.csv (and retest_<annotator>.csv)")
    parser.add_argument("--fixed-requirements", action="store_true",
                        help="show the sheet's central-requirement lists read-only (second annotator)")
    parser.add_argument("--no-retest", action="store_true", help="skip the retest page")
    args = parser.parse_args()
    plan = [(item.split("::")[0], item.split("::")[1].split(",")) for item in args.practice] or None

    out = args.out.expanduser()
    out.mkdir(parents=True, exist_ok=True)
    sheet = f"sheet_{args.annotator}"
    pages = {
        out / f"1_practica_{args.practice_round}.html": page(
            f"Práctica {args.practice_round} (no cuenta)", f"practica_{args.practice_round}",
            practice_pairs(args.seed, args.practice_round, plan)),
        out / "2_anotacion.html": page("Anotación LYNQ", sheet,
                                       sheet_pairs(sheet, args.sheet_dir, args.fixed_requirements)),
    }
    if not args.no_retest:
        retest_dir = out / "3_retest_abrir_7_dias_despues"
        retest_dir.mkdir(parents=True, exist_ok=True)
        pages[retest_dir / "retest.html"] = page("Re-test LYNQ", f"retest_{args.annotator}",
                                                 sheet_pairs(f"retest_{args.annotator}", args.sheet_dir))
    for path, html in pages.items():
        path.write_text(html, encoding="utf-8")
        print(f"-> {path}")


if __name__ == "__main__":
    main()
