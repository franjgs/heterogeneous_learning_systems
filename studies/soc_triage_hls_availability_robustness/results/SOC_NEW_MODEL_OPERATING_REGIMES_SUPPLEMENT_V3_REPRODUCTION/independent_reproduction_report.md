# Operating Regimes V3 independent reproduction

## Execution

- Clean worktree on local branch `archive/soctra-hls-operating-regimes-v3`, HEAD `5464551c7f664ba642f7c9edda0cd3783134bcec`; the branch points exactly to the conservation commit. The research branch and pre-existing worktrees were left untouched.
- The Git checkout is independent and clean; it used the existing conda-forge Python installation rather than a newly provisioned virtualenv/container. Dependency versions are recorded to make that runtime distinction explicit.
- Output directory: `/tmp/soctra_hls_v3_reproduction/`.
- Runtime: Python 3.11.9, macOS 27.2.1 arm64; NumPy 1.26.4, SciPy 1.13.1, Matplotlib 3.10.0. Additional direct plotting dependencies and all study code/config hashes are listed in `environment.json`.
- Commands for the runner, combiner, figure renderer, portable statistical recalculation, and post-fix checks are recorded in `environment.json` (SHA-256 `e8f13637ac19539f64795eafdd964af6b32ae4b74ed2831d75d31d4360fa4ab4`). The original runner invocation completed all tasks and wrote all shards, then exited 1 at its pre-fix final key audit. The preserved combiner and figure renderer both exited 0. No simulation code or frozen inputs were edited.

## Reproduction and comparisons

The four independently generated shards each contain 1,800 policy rows. Their SHA-256 values are byte-for-byte identical to the original shards:

| Shard | SHA-256 |
|---|---|
| 01 | `7ee9329385713867eeb89b7b344c13d147209a3174965d53a277a04c222c6cb3` |
| 02 | `1c0169d4855805323a552f356ecd27224068bd3377c7ce59a7190e5dd72ef96b` |
| 03 | `904a6cfa450ebe5eb8d2dab4f1b803a206ea7855facf2afea94f712dade58b47` |
| 04 | `40ca8f4dbabb9d40a1ecbd0bcf849247a14cbaf2c05aca07fe90d7637cb15a07` |

All 7,200 rows matched on seed, profile/cell, policy, trace SHA, admitted alerts, `R_over_N_shared`, SLA fractions, and every stored validation field. There were 100 seeds, 24 cells, 2,400 seed/cell blocks, 2,400 rows per policy, no missing/duplicate keys, and all policy triplets shared trace hashes. The combiner independently validated full coverage and all episode checks.

The reconstructed aggregate differs from the preserved aggregate only in the four `shards[].path` metadata fields, which point to the new `/tmp` checkout. Its SHA-256 is `98e87b5dd56755d4feecd427dd40224bc2a88553678f729f58eeed5e62e47c4b`; original aggregate SHA-256 is `72ebf6d7ded27b482ee0823b1b4aeb82e54985d83654b3224cb30df0efc5e79e`. All other aggregate fields, including its summaries and validation, compare exactly. No numerical or experimental differences were found.

The runner's original post-run assertion compared expected keys built from `profile_id` against emitted rows keyed by the composite `condition` (`classifier|prevalence|profile`). This was a validation-key mismatch, not a simulation discrepancy: the persisted rows match the originals exactly, and the preserved merger passes against those shards. A maintenance fix after reproduction uses `(profile_id, seed, policy)` for coverage, groups summaries by `profile_id`, and canonicalizes aggregate `condition` metadata to that profile ID. The corrected runner SHA-256 is `9a145d7d1ed8be1ebcc554872a294d6ef02baecf4f881813d77975bcd57f5a38`. The fix was checked against the existing 7,200 rows and matching summaries; no simulations were rerun and no episode metrics changed.

## Independent statistical recalculation

Statistics were recomputed from the reproduced seed-level rows with paired two-sided t 95% intervals (`df=99`), pointwise and unadjusted. All 24 cells' policy means, SLA means, paired contrasts, standard deviations, intervals and positive-difference counts match the aggregate summaries exactly.

| Stationary 3.5× | Published | Recalculated |
|---|---:|---:|
| Mean R/N D1 | 0.56645 | 0.5664474852 |
| Mean R/N P1 | 0.55612 | 0.5561214877 |
| Mean R/N HLS-B | 0.57150 | 0.5715048069 |
| HLS-B − D1 | +0.005057; CI [+0.003145, +0.006970] | +0.0050573217; CI [+0.0031446000, +0.0069700433] |
| HLS-B − P1 | +0.015383; CI [+0.005716, +0.025050] | +0.0153833192; CI [+0.0057162651, +0.0250503733] |
| On-time SLA D1 / P1 / HLS-B | 0.80605 / 0.81623 / 0.81527 | 0.8060529137 / 0.8162287752 / 0.8152692872 |

At 3.5×, HLS-B−D1 differences were positive for 80 seeds, negative for 17 and zero for 3; HLS-B−P1 was positive for 51 and negative for 49. Across 20 pulse cells, mean-R/N leader counts were `D1: 2`, `D1 = HLS-B: 9`, `HLS-B: 9`; the leader was pointwise separated from both alternatives in 7 cells. P1 had the highest mean on-time SLA in 17 cells; in 3 cells all policies were tied at 1.000. These remain descriptive, pointwise comparisons, without multiplicity adjustment.

The independently regenerated summary CSV and figure notes are byte-identical to the preserved versions. Original and regenerated stationary and pulse PDFs render pixel-identically at 2× rasterization, with equal page dimensions; labels, units, series, legend order, scales and intervals correspond. PDF/SVG whole-file hashes differ (SVG dates and generated clip/hatch IDs differ); this is metadata/serialization variation, not a visual or data difference.

## Limits and hashes

Original stored episode rows contain only profile/cell, seed, policy, trace hash, admitted-alert count, R/N, on-time/late/pending SLA fractions, and validation flags. They do **not** preserve separate quality components, waiting distributions, queue trajectories, analyst utilization, or WAPS transition logs. Those measures cannot be compared or reconstructed from the archived V3 outcomes; this is an artifact-coverage limit, not a reproduction mismatch.

Regenerated artifact hashes are in `environment.json` and can be rechecked with `shasum -a 256`. Key outputs:

- Aggregate: `98e87b5dd56755d4feecd427dd40224bc2a88553678f729f58eeed5e62e47c4b`.
- Independent statistics JSON: `cfa0e50a16bf131231556e5d36731a0d26b96bf317d94b163ce639751b642fe3`.
- Summary CSV: `d635ea5aab144db94b388f61b5c7299721770d03561bd8f9f40c5720080475b5`.
- Stationary PDF/SVG: `30a5a51affefe62da5296bb63e8bdc1d458796cbd02f6a7d762db15df41a7157` / `06f61c5156a73b9761987e4891151e5dfab5472813f8358fb694ece9586eb0eb`.
- Pulse PDF/SVG: `91a519a971f523c3e241d8dcabdb665791e7d43e905fceea31fc1655e0100927` / `62dbad3eb687fb377166d5a6ac7d4c9d3ed9935d58e5caf0ad22b8dbeefa820c`.

The historical runner and combiner revisions remain unrecovered. The reproduced shards were generated with the runner preserved at commit `5464551` before the maintenance fix; exact results establish that this conserved code reproduces the archived V3 episodes, not that it is byte-identical to the unavailable historical runner. The post-reproduction audit correction is a separate code-only maintenance change and does not alter the preserved outcomes.
