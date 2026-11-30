# NOMINAL-REF: scope and reproducibility

## Scientific purpose and status

`NOMINAL-REF` is a diagnostic comparator for the exploratory studies
`SOC_HLS_NONSTATIONARY_REGIMES` and `SOC_HLS_SWITCHING_OPPORTUNITY`. It asks how
scheduled D1/P1 switching compares with fixed D1, fixed P1, and HLS-B when
demand alternates between the nominal moderate and overload regimes. The
switching-opportunity study shifts the scheduled boundaries to describe timing
sensitivity. This is exploratory development evidence, not a confirmatory test,
deployable supervisor, or result in the current SOCTRA-HLS manuscript.

The comparator receives the regime calendar as an input. It therefore has
advance knowledge of the planned transition times and selected D1/P1 mode; it
does not estimate demand or discover a regime from observations. Switching is
applied at the next dispatch at or after a boundary. In-flight investigations
are non-preemptive. The schedule is not an optimization oracle and has no
guarantee of being optimal.

These studies use the historical organization model with separate L1 and L2
analyst pools (`simulate_l1_l2`). They do not represent the later shared-queue
junior/senior CONOPS. The implementation is intentionally restored only on the
historical organizational-study branch; it has not been ported to the shared
queue model.

## Historical artifacts

The source study code, configurations, reports, and stored outcomes are in
`studies/soc_human_ai_organization/` and `results/soc_hls_nonstationary/` and
`results/soc_hls_switching_opportunity/`. The evidence was published in commit
`bec423a54588de2e5157265f810f3617d1994b4d` and is reachable from the
`research/soc-human-ai-organization` history.

- Nonstationary pilot: 4 seeds per cell; 96 policy episodes in `episodes.csv`.
- Switching opportunity: 20 paired seeds; 920 policy episodes in `episodes.csv`.
- Both reports label the analyses exploratory. Their stored outputs are
  preserved; this commit does not claim that either full study was rerun.

## Reproduction commands

From the repository root, after installing the project dependencies:

```sh
python studies/soc_human_ai_organization/run_soc_hls_nonstationary.py
python studies/soc_human_ai_organization/summarize_soc_hls_nonstationary.py
python studies/soc_human_ai_organization/run_soc_hls_switching_opportunity.py
python studies/soc_human_ai_organization/summarize_soc_hls_switching_opportunity.py
```

These commands regenerate the historical CSVs and figures and therefore run
simulations. They were **not** executed as part of this code-recovery change.
The stored episode counts, configurations, and report hashes remain the
historical evidence; unit tests establish API behavior, not full experimental
reproduction.

## Validation performed for recovery

`tests/test_nominal_reference.py` checks schedule selection before, exactly at,
between, and after boundaries; successive D1/P1 transitions; non-preemption;
fixed-seed reproducibility; the existing rejection cases for missing schedules,
nonzero initial times, and unsupported modes; and that optional calendar input
does not alter D1, P1, or HLS-B. Regression suites for allocation and the
historical two-pool integration also pass.

The implementation preserves the historical behavior. Its current validation
does **not** reject duplicate, non-finite, or out-of-order transition times.
The selector assumes a chronologically ordered calendar; with an unordered
calendar it can choose a mode inconsistent with the latest timestamp. Such
calendars were not used by the archived runners, whose schedules are generated
in chronological order. This limitation is documented rather than silently
changing the historical implementation; any stricter validation should be a
separately reviewed change.

Passing these unit and regression tests verifies the recovered code path only.
It does not constitute independent reproduction of the 96- or 920-episode
historical studies.
