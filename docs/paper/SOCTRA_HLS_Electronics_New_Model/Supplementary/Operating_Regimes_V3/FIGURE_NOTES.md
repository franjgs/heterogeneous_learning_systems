# New Model operating-regime sensitivity — figure notes

Figure 1a reports mean synthetic R/N and marginal t 95% intervals across 100 seed blocks for stationary multipliers 1, 2.5, 3, 3.5. Figure 1b reports paired policy contrasts with pointwise t 95% intervals (df=99). The corresponding offered-load ratios are 0.287, 0.718, 0.862, 1.005; maximum nominal stationary rho=1.005, below the configured 1.20 high trigger. Because arrivals are stochastic, rolling four-hour estimates can transiently cross the trigger even when the nominal offered rate is below it.

Figure 2 reports nominal mean-R/N leaders in 20 transient load-duration cells. The cell-level tally is D1: 2, D1 = HLS-B: 9, HLS-B: 9; pointwise separation from both alternatives is HLS-B: 7. Ties are printed explicitly with neutral fill. Hatched tiles lack pointwise paired 95% separation; intervals are not multiplicity-adjusted. The dashed line marks the WAPS high trigger rho=1.20. The pulse grid reaches rho_peak=1.292 at 4.5× baseline and crosses the trigger. Stationary 4.0× and 4.5× demand were omitted following blind runtime audit and existing documented intractability, respectively; the stationary curve does not represent nominal offered load above rho=1.005.

On the secondary raw on-time SLA, the highest cell mean is uniquely P1 in 17/20 cells; 3 cells are tied at 1.000 for all three policies. These are mean rankings, not adjusted inferential claims.

Both figures are supplementary exploratory sensitivities, distinct from the preregistered 1,800-episode pulse confirmation. Results are conditional on the synthetic shared-queue model, one LightGBM A+C operating point and the 19/14,449 label-prevalence proxy. They do not establish human investigative accuracy or field effectiveness.
