# Operating-regime figures: publication rendering

Both figures are presentation-only renderings of the frozen V3 seed-level outcomes and cell-summary CSV. No simulation or source-data rewrite is performed by `render_operating_regimes_publication.py`.

## Figure 7: stationary demand

Four discrete tested loads are shown at 1×, 2.5×, 3×, and 3.5× baseline; their archived peak-load ratios are ρ=0.287209, 0.718022, 0.861627, and 1.005231. Panel (a) uses marginal seed-level 95% t intervals. Panel (b) uses paired seed-level intervals for WAPS−CUAS and WAPS−DOS. There are no connecting lines or interpolated loads. The nominal LP reference capacity is ρ=1. The 3.5× mean WAPS−DOS difference is positive, but only 51/100 paired seed differences are positive; the mean interval must not be read as typical-seed dominance.

## Figure 8: transient demand

The matrix displays mean R/N leaders across 20 pulse cells (four durations by five archived ρ values). Cell text identifies CUAS, WAPS, or a numerical CUAS/WAPS tie using the source tolerance 1e-12. A filled dot separately marks a single leader whose pointwise paired 95% t intervals exclude zero in its favor against both alternatives. The source gives 2 CUAS-only, 0 DOS-only, 9 WAPS-only and 9 numerical CUAS/WAPS ties; 7/20 cells meet the pointwise separation rule. This is exploratory and unadjusted for multiplicity. Raw SLA leaders are DOS-only in 17 cells and all-policy numerical ties in 3.

`figure_redesign_validation.json` records source hashes, cell-level labels, interval calculations, and output hashes.
