# SOCTRA–HLS supplementary sensitivity analysis

This directory contains an exploratory paired-seed analysis of the frozen SOCTRA–HLS confirmatory experiment. It does not modify the confirmatory protocol, manuscript, simulator, policies, or original result archive.

## Frozen inputs

The source checkout is revision `6e300bd11cc860a70d79ec08a1229c5407fe4938`.

- Configuration: `studies/soc_triage_hls_availability_robustness/config/SOC_SHARED_QUEUE_WAPSB_CONFIRMATORY_V1.json` — SHA-256 `82360f54bf51b28c2ef6409ff263e8bfe2cce0aa44c9e0a40c3e172f10ddd999`.
- Results: `studies/soc_triage_hls_availability_robustness/results/SOC_SHARED_QUEUE_WAPSB_CONFIRMATORY_V1_RESULTS.json.gz` — SHA-256 `fdc01761c4de9b0c4fda1354c0c9894236b9621cc3d73885f2705a816e4cfd16`.
- The configuration's recorded simulation source commit is `301adf286bf88c94070b7e41312381a18c4bbaee`.
- `sensitivity_config.json` versions the λ/γ grids, seeds, episode/condition counts, bootstrap settings, paired interval method and replay tolerances used by the analysis.
- Seed blocks: `202612010001`–`202612010100`; six profile × classifier conditions; D1, P1 and HLS-B per seed.

The archive has 1,800 seed-policy episode summaries and paired trace hashes. It does not contain per-alert difficulty/competence contributions or the original per-alert assignment/event ledger. Therefore, (J_\lambda) is calculated directly from archived seed-level SLA and (R/N); (J_\gamma) is calculated from a deterministic replay.

## Reproduction

Run this script from a clean checkout of the manuscript branch (the branch containing this directory). Create a separate frozen source worktree for the inputs and replay engine:

```sh
git worktree add --detach /tmp/soctra-sensitivity-source 6e300bd11cc860a70d79ec08a1229c5407fe4938
python studies/soc_triage_hls_integration_synthesis/sensitivity_analysis/analyze_sensitivity.py \
  --source-root /tmp/soctra-sensitivity-source
```

The script validates the input hashes, performs the 1,800 deterministic policy replays, and writes CSV, JSON, PDF, SVG and Markdown outputs in this directory. `--reuse-replay` may be used only when the seed-level replay CSVs from a completed run already exist and have been integrity-checked; it skips the simulation replay.

Recorded environment: Python 3.11.9, NumPy 1.26.4, SciPy 1.13.1, Matplotlib 3.10.0, macOS 27.2.1 arm64. Python's standard library supplies CSV, gzip, JSON, hashing and statistics. The paired bootstrap has 10,000 seed-block resamples and fixed RNG seed `53020261129`. Confidence intervals are pointwise two-sided paired t intervals with absolute and relative replay tolerances of `1e-10`.

## Files

- `analyze_sensitivity.py`: full analysis, replay, validation and figure-generation driver.
- `SENSITIVITY_REPORT.md`: scientific report, validation, numerical results, proposed supplementary-results text and suggested minimal manuscript qualifications. The manuscript itself is not edited.
- `j_lambda_policy_means.csv`, `j_lambda_paired_contrasts.csv`: means, paired differences, confidence intervals, seed wins and ties at each quality weight.
- `lambda_crossings_bootstrap.csv`: mean crossings plus all-finite and in-range conditional bootstrap intervals, outside-domain and undefined counts.
- `gamma_replay_seed_policy.csv`: seed/policy-level replay scores, trace/alert matches, replayed assignment fingerprints and internal assignment checks.
- `j_gamma_policy_means.csv`, `j_gamma_paired_contrasts.csv`: means and paired contrasts for each difficulty penalty.
- `gamma_replay_validation.json`, `validation_results.csv`: machine-readable validation record.
- `figure_A_*`, `figure_B_*`, `figure_C_*`: publication-ready PDF and SVG figures.
- `analysis_manifest.json`: environment, input/source hashes, tolerances, analysis parameters and output SHA-256 inventory.

No industrial SOCTRA alert records are included. The replay operates on synthetic shared-queue traces defined by the frozen experiment.
