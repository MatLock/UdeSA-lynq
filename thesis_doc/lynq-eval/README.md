# lynq-eval

Thesis evaluation of the LyNQ score: does matching on LLM-generated similarity
tags rank candidates closer to human judgement than literal skill coverage?

It runs against the deployed platform through lynq-bff — the same extraction
endpoints the feed and the resume flow use — and scores every pair locally with
a port of `LyNQScoreCalculator` (`lynq_eval/score.py`, pinned by
`tests/test_score.py`) plus its ablations: `literal`, `tags_only`,
`production`, `union` and `weighted(alpha)`.

- `scripts/` — login, sampling, extraction, stability report, annotation sheets, analysis.

Requires Python 3.12 and `requests`; everything else is standard library.

```bash
python3 -m unittest discover -s tests -t .
```

`data/` and `results/` hold resumes and labels, and `docs/` the protocol, rubric
and thesis drafts: all three stay on the author's machine and are git-ignored. Set
`LYNQ_EVAL_DATA` / `LYNQ_EVAL_RESULTS` to work on another directory.
