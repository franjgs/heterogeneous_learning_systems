# SOCTRA-HLS experimental development archive

This archive preserves five previously local-only source artifacts exactly as
found in the development worktree. SHA-256 checksums are listed in
`EXPERIMENTAL_DEVELOPMENT_SHA256SUMS`.

## V1 and V2 status

V1 and V2 were stopped attempts to develop the Operating Regimes supplement,
not completed experiments. The V1 record states that 260/2,400 seed-cell blocks
(780 policy episodes) ran in memory before an outcome-blind design audit; no
output file was written and no outcome summaries were inspected. The V2 record
states that workers stopped before writing shards or a merged result and before
any outcome metrics were inspected. Their seed ranges and configurations are
preserved for provenance only. They must not be cited as completed results.
Completed V3 is a separate archived study.

## Preserved files and generator dependencies

- V1 and V2 JSON configs and Markdown protocols are retained unchanged.
- `make_paper_confirmatory_primary_figure.py` reads the frozen
  `SOC_SHARED_QUEUE_WAPSB_CONFIRMATORY_V1_ANALYSIS.json`, uses Python's `json`
  and `pathlib`, plus Matplotlib and SciPy (`scipy.stats.t`), and writes the
  confirmatory primary PDF to the manuscript figures directory. This archive
  does not execute the generator or alter any manuscript figure.
- The analysis input is already present in the base repository at
  `studies/soc_triage_hls_availability_robustness/results/`.

## Data protection

The archived files contain experiment design, source code, and protocol
history. They contain no SOCTRA source or processed dataset, credentials, or
per-alert operational records. The repository `.gitignore` continues to
exclude `/data/soctra/` and source dataset CSVs.
