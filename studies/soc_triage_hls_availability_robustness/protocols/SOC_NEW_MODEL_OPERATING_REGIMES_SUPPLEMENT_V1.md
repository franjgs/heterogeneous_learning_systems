# New Model operating-regime sensitivity — frozen supplementary protocol

**Study ID:** `soc-new-model-operating-regimes-supplement-v1`  
**Status:** supplementary exploratory sensitivity; separate from the preregistered confirmatory pulse trial.  
**Model generation:** single logical shared queue; no Old Model evidence is reused.

## Question and estimands

The analysis describes how D1, P1, and HLS-B compare as offered load rises in the New Model and how the mean leader changes across pulse intensity and duration. The primary simulated endpoint is the New Model's synthetic `R/N` quality-and-punctuality composite. Raw on-time SLA is secondary. The paired seed block is the unit of analysis. Cellwise contrasts use two-sided paired t intervals (95%, df=99); all intervals are pointwise and descriptive, with no familywise multiplicity adjustment. This is not an additional confirmatory test.

## Fixed model assumptions

The 24x7 organization contains five juniors eligible only for ordinary work and three seniors eligible for ordinary and specialized work. SOCTRA recommendations are assumed accepted, after which exactly one investigation is performed per alert in the shared logical queue. There is no L1-to-L2 hand-off or second investigation. The sole classifier operating point is LightGBM A+C (`pD=0.8421`, `pFA=0.0450`); the standardized label prevalence `19/14449` is used only as a synthetic need proxy. The shared-roster reference capacity is 31.4022238554 offered alerts/h, and `rho` is offered rate divided by that configured LP throughput.

## Conditions and pairing

The stationary curve uses offered-load multipliers `[1.0, 2.5, 3.0, 3.5]` relative to the empirical baseline arrival rate 9.019/h. The regime map uses a 1x baseline from hour 0 through hour 36, a pulse multiplier in `[2.5, 3.0, 3.5, 4.0, 4.5]` for a duration in `[4, 8, 12, 24]` h, then 1x recovery through the 168 h admission horizon. Every episode is evaluated through hour 336. Each of the 24 cells uses the same 100 seed IDs; within a cell, D1, P1 and HLS-B receive exactly the same transformed marked alert trace. For each seed, a single highest-intensity (4.5x) marked stream is monotonically time-changed to produce all load profiles; project, severity, complexity, latent need, triage marks and relative deadlines are preserved.

This creates 24 cells × 100 paired seed blocks × 3 policies = 7,200 policy episodes. Classifier, prevalence, staffing, service distributions, HLS-B thresholds, simulator, admission/evaluation windows and endpoint definitions are held fixed.

## Analysis and interpretation

For every cell, report each policy's mean `R/N` and paired contrasts HLS-B−D1, HLS-B−P1, and P1−D1. Also report the paired confidence interval and on-time SLA descriptively. In the regime map, the nominal mean leader is identified by the largest mean `R/N`; a cell is marked as separated only if the leader's pointwise paired interval versus each alternative excludes zero in its favor. All other cells are labeled unresolved. This descriptive separation rule is not a multiplicity-controlled declaration of dominance. Curves and maps describe model-conditional response, not empirical human effectiveness or guaranteed field performance.

## Reproducibility and validation

The JSON config records all seed IDs, profiles and assumptions. The runner stores compact seed-level outcome rows, trace digests, validation counts and SHA-256 fingerprints of the runner, config and model source. Checks require exactly 100 blocks per cell, three policies per block, same-trace identity, one episode per admitted alert, role eligibility, non-overlapping analyst service, route/recommendation agreement and SLA balance. The existing preregistered confirmatory results and files are not modified.
