# Supplementary sensitivity analysis: SOCTRA–HLS quality and punctuality

## Motivation and estimands

The confirmatory outcome rewards an on-time investigation by its modeled competence and task difficulty. Because the quality multiplier is synthetic, this supplementary, exploratory analysis asks whether the policy ordering depends on how punctuality and modeled quality are combined. It does not amend the frozen confirmatory protocol or its primary result.

For a seed block, $J_\lambda=(1-\lambda)\,SLA+\lambda(R/N)$ for $\lambda\in\{0,.05,.10,.25,.50,.75,1\}$. Thus $\lambda=0$ is raw SLA and $\lambda=1$ is the published $R/N$. The second analysis replays each episode and computes $J_\gamma=N^{-1}\sum_a I_a c_a(1-\gamma q_a)$ at $\gamma\in\{0,.175,.35,.50\}$; $\gamma=.35$ must recover the archived $R/N$.

## Data provenance and method

- Frozen source revision: `6e300bd11cc860a70d79ec08a1229c5407fe4938`; the archived configuration itself records source experiment commit `301adf286bf88c94070b7e41312381a18c4bbaee`.
- Configuration SHA-256: `82360f54bf51b28c2ef6409ff263e8bfe2cce0aa44c9e0a40c3e172f10ddd999`; compressed 1,800-episode archive SHA-256: `fdc01761c4de9b0c4fda1354c0c9894236b9621cc3d73885f2705a816e4cfd16`.
- Six profile × classifier conditions, 100 paired seed blocks each, seeds `202612010001`–`202612010100`; 1,800 policy episodes total.
- Paired unit: seed within condition. Confidence intervals are pointwise, two-sided paired t intervals with 99 degrees of freedom; win counts are seed-level sign counts. No multiplicity adjustment was applied because these analyses are exploratory.
- Crossing points solve the linear mean contrast. Paired block bootstrap: 10,000 resamples, seed `53020261129`. Bootstrap roots outside [0,1] and undefined roots are explicitly counted; conditional in-range intervals are labeled as such.
- For $J_\gamma$, 1,800 deterministic replays used the frozen trace generator, policy engine, profiles, classifier points, prevalence, eligibility, service model and deadlines. Every replayed trace hash and alert count was compared with the archive. Original assignment/event ledgers are not stored, so replay assignment hashes are retained for identification but cannot be compared to original per-alert assignments.

## Validation

The archived JSON has 1,800 episode rows; all six conditions have the expected paired seeds and D1/P1/HLS-B rows. $J_\lambda$ at 0 and 1 equals archived SLA and $R/N$ exactly. Its embedded validation is `True`. Replay validation: 1,800/1,800 trace hashes and alert totals match exactly; SLA matches exactly (max absolute error 0); $R/N=J_0.35$ matches within absolute/relative tolerance 1e-10 (maximum absolute error 9.99e-16). All replay assignments are unique, junior eligibility holds, and no analyst overlaps. The archived outputs do not contain assignment IDs, so equality of the original and replayed assignment ledgers is untestable.

## Results A: quality weight $\lambda$

### Primary LightGBM, 4.5×/24 h

| λ | D1 mean | P1 mean | HLS-B mean | HLS-B−P1 (95% CI) | HLS-B wins / P1 wins / ties |
|---:|---:|---:|---:|---:|---:|
| 0 | 0.846700 | 0.902320 | 0.900732 | -0.001589 [-0.002712, -0.000465] | 39 / 58 / 3 |
| 0.05 | 0.833585 | 0.886633 | 0.886462 | -0.000171 [-0.001272, 0.000930] | 49 / 51 / 0 |
| 0.1 | 0.820471 | 0.870946 | 0.872193 | 0.001247 [0.000167, 0.002327] | 58 / 42 / 0 |
| 0.25 | 0.781127 | 0.823885 | 0.829385 | 0.005500 [0.004484, 0.006516] | 87 / 13 / 0 |
| 0.5 | 0.715555 | 0.745450 | 0.758039 | 0.012589 [0.011673, 0.013505] | 99 / 1 / 0 |
| 0.75 | 0.649983 | 0.667015 | 0.686693 | 0.019677 [0.018852, 0.020503] | 100 / 0 / 0 |
| 1 | 0.584411 | 0.588580 | 0.615346 | 0.026766 [0.026018, 0.027514] | 100 / 0 / 0 |

At λ=0 P1 leads HLS-B on raw SLA; at λ=1 HLS-B leads both fixed policies. In the primary condition the paired HLS-B−P1 contrast is not distinguishable from zero at λ=.05, while its pointwise interval is above zero by λ=.10. Across conditions, the mean-performance leader is P1 for all six cells at λ=0 and .05, HLS-B for four of six at λ=.10, and HLS-B for all six at λ=.25 through 1. These grid comparisons are exploratory; intervals are pointwise.

### Mean crossing points and paired bootstrap uncertainty

| Profile | Classifier | Contrast | λ* | Bootstrap 95% interval (all finite roots) | Outside [0,1] | Undefined | In-range conditional 95% interval |
|---|---|---|---:|---:|---:|---:|---:|
| pulse_4_5x_24h | Bayesian MLP | HLS-B−P1 | 0.071667 | [0.0371, 0.1044] | 0.00% | 0.00% | [0.0371, 0.1044] |
| pulse_4x_48h | Bayesian MLP | HLS-B−P1 | 0.086720 | [-0.0418, 0.2136] | 9.14% | 0.00% | [0.0090, 0.2163] |
| pulse_4_5x_24h | LightGBM | HLS-B−P1 | 0.056024 | [0.0178, 0.0939] | 0.20% | 0.00% | [0.0185, 0.0939] |
| pulse_4x_48h | LightGBM | HLS-B−P1 | 0.119829 | [-0.0137, 0.2549] | 4.10% | 0.00% | [0.0153, 0.2556] |
| pulse_4_5x_24h | LSEnsemble | HLS-B−P1 | 0.068654 | [0.0336, 0.1027] | 0.01% | 0.00% | [0.0336, 0.1027] |
| pulse_4x_48h | LSEnsemble | HLS-B−P1 | 0.145812 | [0.0111, 0.2794] | 1.70% | 0.00% | [0.0275, 0.2802] |

The six published mean crossings are recovered to rounding: 0.056024, 0.068654, 0.071667 for 4.5×/24 h (LightGBM, LSEnsemble, Bayesian MLP), and 0.119829, 0.145812, 0.086720 for 4×/48 h. Some bootstrap roots fall outside the metric's [0,1] domain (up to 9.14% for Bayesian MLP at 4×/48 h); these remain counted and included in the all-finite root interval. No bootstrap replicate was undefined. Conditional in-range intervals are descriptive and must not replace the unconditional accounting.

For HLS-B versus D1, the six point crossings range from 2.2453 to 2.3661, outside the admissible λ range; all 10,000 bootstrap roots per condition are also outside [0,1], with no undefined roots. HLS-B's mean advantage over D1 therefore persists across the tested convex mixture, whereas HLS-B versus P1 depends on λ.

## Results B: difficulty penalty $\gamma$

### Primary LightGBM, 4.5×/24 h

| γ | D1 mean | P1 mean | HLS-B mean | HLS-B−D1 (95% CI) | HLS-B−P1 (95% CI) |
|---:|---:|---:|---:|---:|---:|
| 0 | 0.706467 | 0.713119 | 0.745399 | 0.038932 [0.036708, 0.041156] | 0.032280 [0.031371, 0.033189] |
| 0.175 | 0.645439 | 0.650850 | 0.680373 | 0.034934 [0.032905, 0.036962] | 0.029523 [0.028695, 0.030351] |
| 0.35 | 0.584411 | 0.588580 | 0.615346 | 0.030935 [0.029102, 0.032769] | 0.026766 [0.026018, 0.027514] |
| 0.5 | 0.532101 | 0.535207 | 0.559609 | 0.027509 [0.025840, 0.029177] | 0.024402 [0.023722, 0.025083] |

Across all six conditions and all four γ values, HLS-B has the highest mean score; all 48 HLS-B−D1/P1 pointwise paired 95% intervals are above zero. The mean HLS-B−P1 difference across conditions ranges from 0.02197–0.03279 at γ=0, 0.01862–0.02719 at γ=.35, and 0.01718–0.02479 at γ=.50. Increasing γ reduces, but does not remove, the observed advantage in these replayed conditions. This robustness is conditional on the frozen synthetic difficulty/competence model, not empirical human-quality calibration.

## D1 implementation audit and manuscript reproducibility

In the frozen source, `_dispatch_d1` is `src/hls/rq1_allocation.py:1054–1135` (order shuffle at 1065; risk and peer count at 1073–1083; lexicographic key at 1087–1092); the seeded RNG is initialized at `:278`. D1 shuffles currently free analysts with `random.Random(random_seed)`, then assigns sequentially from remaining eligible tasks. Its risk is $\min(1,\max(0,(T_{ia}-(d_a-t))/T_{ia}))$. The selection key is descending predicted deadline risk, descending own competence, ascending count of other currently free eligible analysts, then ascending deadline, arrival and alert ID. It is local/sequential, not a global matching optimization. The manuscript subsection `docs/paper/SOCTRA_HLS_Electronics_New_Model/Sections/04_HLS_SOC_Model.tex:30–37` describes the concepts and tie-break family, but not the exact risk formula, lexicographic directions, or seeded RNG construction. It is adequate as a high-level description but is not sufficient alone for exact independent reimplementation; the archived code is needed.

## Interpretation and limitations

The advantage of HLS-B is not invariant to the utility definition: pure SLA (λ=0) favors P1 in all six cells; HLS-B's mean advantage over P1 begins only above a condition-specific crossing, approximately 0.056–0.146. In contrast, varying the difficulty penalty from 0 to .50 preserves HLS-B's advantage over both policies in all six replayed cells. The two analyses address different sensitivities: λ explicitly trades quality against timeliness, whereas γ changes only the assumed within-quality discount for difficulty.

The intervals are pointwise exploratory intervals, not simultaneous uncertainty bands or new confirmatory tests. The six conditions share paired seeds by design; no universal dominance claim follows. γ is synthetic, and policy-level assignments cannot be byte-compared because the original archive stores summary rows and trace hashes rather than per-alert assignments. Replay matches archived traces, alert totals, SLA, and the reference R/N to numerical tolerance.

## Proposed supplementary-results text for Electronics

> We evaluated the sensitivity of the collective outcome to its utility definition using the original 100 paired seed blocks in each of six confirmatory conditions. For the convex mixture $J_\lambda=(1-\lambda)SLA+\lambda(R/N)$, P1 led HLS-B in mean performance at $\lambda=0$ and $0.05$ in all six conditions, while HLS-B led in all six at $\lambda\geq0.25$. The estimated HLS-B/P1 mean crossings ranged from 0.056 to 0.146; seed-block bootstrap uncertainty was broad in some 4×/48 h cells and included roots outside [0,1]. A deterministic 1,800-episode replay recalculated per-alert outcomes for difficulty penalties $\gamma\in\{0,0.175,0.35,0.50\}$. HLS-B retained higher mean $J_\gamma$ than D1 and P1 in all six cells at all four values, with pointwise paired intervals above zero. These exploratory findings indicate that HLS-B's advantage is sensitive to how quality is traded against raw punctuality, but stable to the tested difficulty-penalty coefficients under the fixed synthetic quality model.

## Suggested minimal manuscript changes (not applied)

- **Discussion:** qualify robustness as metric-dependent; state that P1 is preferred at the pure-SLA endpoint and that HLS-B/P1 crossings depend on profile/classifier, while noting the separate γ robustness is conditional on synthetic quality assumptions.
- **Conclusions:** avoid implying objective-invariant superiority; describe the contribution as a gain for the prespecified quality-weighted timely-completion objective, with a trade-off against raw SLA and exploratory sensitivity support over γ∈[0,.5].
- Keep these analyses supplementary and label all intervals exploratory/pointwise; do not alter the original confirmatory decision.
