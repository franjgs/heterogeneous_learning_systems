# New Model operating-regime sensitivity — frozen supplementary protocol V3

**Study ID:** `soc-new-model-operating-regimes-supplement-v3`  
**Status:** supplementary exploratory sensitivity; separate from the preregistered confirmatory pulse trial.  
**Model generation:** single logical shared queue; no Old Model evidence is reused.

## Blind amendment history

V1 was stopped before inspecting outcomes after a blind audit requested a stationary load point closer to/above capacity. It had simulated 260 of 2,400 seed-cell blocks in memory; only progress counters were displayed and no results file was written. V2 added stationary 4.0× load, but its four-process run completed the first four stationary conditions through 3.5× and then did not finish the next 25-seed-cell shard batches under 4.0× stationary demand during a 120 s runtime audit. No cell-level metrics were displayed or inspected, and no shard file was written. The 4.0× stationary cell was therefore removed for tractability before outcome inspection. V3 retains the V2 seed range `900000101`–`900000200`; the deterministic blocks run in aborted attempts are repeated only as the same seed-level observations and are counted once in the final V3 artifact. The earlier V1 seed range `900000001`–`900000100` remains excluded.

The stationary curve uses `[1.0, 2.5, 3.0, 3.5]×` baseline rates, corresponding to `rho≈[0.287, 0.718, 0.862, 1.005]` against shared-roster LP capacity 31.4022238554 alerts/h. It approaches the capacity boundary but does not reach the HLS-B high trigger `rho=1.20`. The 4.0× stationary condition would have `rho≈1.149`; it is omitted after the measured cost above. A 4.5× stationary point would have `rho≈1.292` but is excluded based on the existing exploration note documenting computationally intractable D1 queue growth under sustained 4.5× demand. The pulse grid retains 4.5× finite-duration overload and recovery; its maximum peak `rho≈1.292` crosses the HLS-B trigger. The manuscript figure and prose must not imply that stationary demand crossed the HLS-B trigger.

## Question and estimands

The analysis describes how D1, P1, and HLS-B compare as offered load rises in the New Model and how the mean leader changes across pulse intensity and duration. The primary simulated endpoint is the New Model's synthetic `R/N` quality-and-punctuality composite. Raw on-time SLA is secondary. The paired seed block is the unit of analysis. Cellwise contrasts use two-sided paired t intervals (95%, df=99); all intervals are pointwise and descriptive, with no familywise multiplicity adjustment. This is not an additional confirmatory test.

## Fixed model assumptions

The 24×7 organization contains five juniors eligible only for ordinary work and three seniors eligible for ordinary and specialized work. SOCTRA recommendations are assumed accepted, after which exactly one investigation is performed per alert in the shared logical queue. There is no L1-to-L2 hand-off or second investigation. The sole classifier operating point is LightGBM A+C (`pD=0.8421`, `pFA=0.0450`); the standardized label prevalence `19/14449` is used only as a synthetic need proxy. HLS-B uses the shared-roster LP reference capacity 31.4022238554 alerts/h and the established 4 h trailing-window hysteresis thresholds of 1.05/1.20.

## Conditions and pairing

The stationary curve uses multipliers `[1.0, 2.5, 3.0, 3.5]` relative to baseline 9.019 arrivals/h. The regime map uses a 1× baseline from hour 0 through hour 36, a pulse multiplier in `[2.5, 3.0, 3.5, 4.0, 4.5]` for a duration in `[4, 8, 12, 24]` h, then 1× recovery through the 168 h admission horizon. Every episode is evaluated through hour 336. Each of the 24 cells uses the same 100 V2 seed IDs; within a cell, D1, P1 and HLS-B receive exactly the same transformed marked alert trace. For each seed, a single highest-intensity (4.5×) marked stream is monotonically time-changed to produce all load profiles; project, severity, complexity, latent need, triage marks and relative deadlines are preserved.

This creates 24 cells × 100 paired seed blocks × 3 policies = 7,200 policy episodes. Classifier, prevalence, staffing, service distributions, HLS-B thresholds, simulator, admission/evaluation windows and endpoint definitions are held fixed.

## Analysis and interpretation

For every cell, report each policy's mean `R/N` and paired contrasts HLS-B−D1, HLS-B−P1, and P1−D1. Also report paired confidence intervals and on-time SLA descriptively. In the regime map, the nominal mean leader is identified by the largest mean `R/N`; a cell is marked as separated only if the leader's pointwise paired interval versus each alternative excludes zero in its favor. This descriptive separation rule is not a multiplicity-controlled declaration of dominance; labels identify a mean leader, not a universally dominant policy. Curves and maps describe model-conditional response, not empirical human effectiveness or guaranteed field performance.

## Reproducibility and validation

The V3 JSON config records all seed IDs, profiles and assumptions. The runner stores compact seed-level outcome rows, trace digests, validation counts and SHA-256 fingerprints of the runner, config and model source. Four process shards run independent seed×condition blocks; each block draws one trace and runs the three policies serially on that trace. Shard merge checks require exactly 100 blocks per cell, three policies per block, same-trace identity, complete expected key sets without duplicates, one episode per admitted alert, role eligibility, non-overlapping analyst service, route/recommendation agreement and SLA balance. The existing preregistered confirmatory results and files are not modified.
