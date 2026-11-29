# SOCTRA–HLS Operating Regimes V3: reproducibility and provenance

## Preserved evidence

This archive records the V3 supplementary operating-regime study on the shared-queue New Model. The archival checkout is based on commit `9610593101f2f38fafe2a950700ea26f67c67943` (the manuscript publication revision; parent `322e014b8de71d9fb7e76dba596b26d5f8f2ed57`). The machine-readable inventory is `results/SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3_MANIFEST.json`.

The frozen design contains seeds `900000101`–`900000200`, 24 cells, 100 replications per cell, and 7,200 policy episodes. Four source shards contain 1,800 episodes each. The study includes only the V3 New Model artifact set; V1/V2 stopped attempts are not mixed into its outcomes. Its protocol describes 4 stationary and 20 pulse cells, three policies per seed/cell, shared marked traces, and the stated synthetic `R_over_N_shared` outcome.

To avoid duplicating files already committed with the manuscript, the aggregate JSON, interpretive note, protocol, CSV summaries, figure notes, and PDF/SVG figures remain at the paths listed in the manifest under `docs/paper/SOCTRA_HLS_Electronics_New_Model/`. The protocol path under this study's `protocols/` directory is a relative symlink to that preserved copy, so the unmodified V3 scripts resolve and hash the same protocol without a duplicate file. The reproducible study code, frozen V3 configuration, and four original shards are retained under this study directory. The manuscript figures under `Figures/` are preserved unchanged.

## Historical code-hash discrepancy

The V3 result JSON declares historical runner SHA-256 `1638aad2a2c5e20da5561902e9c15c23a92246afe58d1028d3d73660e1311c65`; the conserved runner is `b859f58bcec4a862bd41218f3b230d6f2a2d138f4a2d35705cbe92e9f03d0be1`. It declares historical combiner SHA-256 `971712d8bacc52c1a8fad555eb2e24db33b75f82a4f760c0175371ce3bfdb426`; the conserved combiner is `2ca1a4b496840abb4a3ceca76490a8d4cb09fb5530e2b72fe3203a7457d4f4b5`. The historical versions were not recovered. Do not rewrite the frozen results to replace declared hashes with the hashes of the currently preserved scripts.

## Verification status (no campaign run here)

- **Artifact SHA-256:** checked against the inventory, including source shards and the manuscript-package copies.
- **Aggregate reconstruction:** checked by merging the four shards and comparing the reconstructed aggregate content with the preserved aggregate. The merged observations, pairing checks, summaries, and validation agree. The aggregate records absolute shard paths, so a merge from a different checkout path can differ in those path fields and in whole-file hash even when the observations agree.
- **Structure:** checked as 100 distinct seeds, 24 cells, 2,400 seed/cell blocks, 7,200 policy outcomes, 2,400 outcomes per policy, four 1,800-outcome shards, no missing or duplicate policy rows, and paired trace identity across policies.
- **One-cell replay:** previously checked for `steady_1x`, seed `900000101`, with all three policies; outcomes and trace hash matched the preserved shard. This is a smoke check, not an independent full reproduction.
- **Full 7,200-episode reproduction:** **pending**. No simulations were run for this archive. Reproduction is not declared complete.
- **Figure regeneration:** not performed. Preserved manuscript PDFs were checked byte-for-byte against the corresponding V3 package PDFs.

The frozen result metadata reports Python `3.11.9`. The repository requires Python `>=3.10`; `pyproject.toml` declares optional SciPy `>=1.10` for the relevant calibration extra, but the exact SciPy version used to produce V3 is not recorded. The result metadata does not pin all transitive dependency versions. This limits exact environment recreation.

## Reproduction commands

Use a fresh independent checkout of the archive commit, with the repository's declared Python dependencies installed. Keep all regenerated outputs in a separate temporary directory so the preserved shards and manuscript package remain untouched. From the repository root, execute:

```bash
python -c 'from studies.soc_triage_hls_availability_robustness import run_new_model_operating_regimes_supplement as r; r.run(output_path="/tmp/soctra_hls_v3_reproduction/SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3.json")'
python -c 'from pathlib import Path; from studies.soc_triage_hls_availability_robustness import merge_new_model_operating_regimes_supplement as m; p=Path("/tmp/soctra_hls_v3_reproduction"); m.merge(shard_dir=p/"SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3_shards", output_path=p/"SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3.json")'
python -c 'from pathlib import Path; from studies.soc_triage_hls_availability_robustness import make_new_model_operating_regimes_supplement_figure as f; p=Path("/tmp/soctra_hls_v3_reproduction"); f.render(data_path=p/"SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3.json", output_dir=p/"SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3_FIGURES")'
```

These commands are recorded for future reproduction only; they were not run as a campaign during this archival task. The first command runs all 7,200 episodes and writes four shards plus an aggregate under `/tmp/soctra_hls_v3_reproduction/`. Then the second command re-merges those shards and the third renders figures and summaries from that regenerated aggregate. Compare outputs with the preserved artifacts. A whole-file aggregate hash comparison across checkout locations must account for the absolute shard paths noted above; do not silently normalize or edit frozen evidence.
