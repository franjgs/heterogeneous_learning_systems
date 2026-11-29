# SOCTRA–HLS manuscript context

**Purpose.** Working scientific and editorial reference for future revisions. This note was prepared by reading the LaTeX, bibliography, supplementary V3 artifacts, and repository state present on 2026-11-29. The manuscript and its outputs are the primary authority; this note is a navigational summary and must be refreshed after approved edits.

## A. Canonical location

- Repository root: `heterogeneous_learning_systems/`
- Canonical manuscript directory: `docs/paper/SOCTRA_HLS_Electronics_New_Model/`
- Main source: `main.tex`; compiled PDF: `main.pdf`.
- Distinct prior version: `docs/paper/SOCTRA_HLS_Electronics_Old_Model/` (contains `main.tex`, `refs.bib`, its own `Sections/`, figures, and `SOCTRA_HLS_Old_Model.pdf`). Do not treat it as the current paper.
- The current PDF is supplied as an artifact. This review did not recompile or visually inspect pages.

## B. Git reference and status at capture

- Branch: `research/soctra-hls-integration-synthesis`
- HEAD: `21682c3240fb281ddb01ed793e443f6184112d4d`
- `docs/paper/` was entirely untracked (`?? docs/paper/`); none of the New Model manuscript files were tracked at capture. Thus the local manuscript cannot be reconstructed from this HEAD alone. The LaTeX data-availability statement instead cites repository commit `322e014b8de71d9fb7e76dba596b26d5f8f2ed57` (short hash; source artifacts for this paper package are not tracked at current HEAD).
- Other pre-existing local changes observed: modified `.gitignore`, `src/hls/rq1_allocation.py`, `src/hls/rq1_l1_l2.py`; untracked `.DS_Store` files and `studies/soc_triage_hls_integration_synthesis/SOCTRA_ORIGINAL_DATASET_TRACEABILITY_AUDIT.md`. Preserve these when making future edits.

## C. File inventory

### Manuscript package

- `main.tex`: MDPI Electronics class, title/authors/metadata, abstract, section order, author statements, data availability, bibliography inclusion.
- `Sections/01_Introduction.tex` through `Sections/09_Conclusions.tex`: all nine scientific sections; section guide below.
- `refs.bib`, `main.bbl`: bibliography source and generated bibliography; `main.aux`, `main.blg`, `main.out`: LaTeX/BibTeX build by-products.
- `Definitions/`: MDPI template class/styles, bibliography styles, journal names, logos and Unicode helper files.
- Root styles: `bbm.sty`, `mathcomp.sty`, `verse.sty`.
- `README_Overleaf.txt`: Overleaf import and supplementary reproducibility note.
- `main.pdf`: current manuscript rendering.
- `Figures/`: `soctra_context_task_comparison.pdf`, `soctra_hls_integrated_architecture.pdf`, `soctra_hls_confirmatory_primary.pdf`, `soctra_hls_phase_complementarity.pdf`, `soctra_hls_senior_workload.pdf`, `soctra_hls_new_model_stationary_load_response.pdf`, `soctra_hls_new_model_pulse_operating_regimes.pdf`.
- `Supplementary/Operating_Regimes_V3/`: frozen protocol (`SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3.md`), configuration/results JSON, cell summary CSV, two vector figures in PDF/SVG, figure notes and interpretive note, runner/merge/figure scripts, and V1/V2 aborted-attempt records. JSON and CSV contain seed/cell-level results and validation/provenance information; do not infer result values from the figures alone.

### Source mapping

| Subject | Source location |
|---|---|
| Title, abstract, keywords, section assembly, declarations | `main.tex` |
| Motivation, research question, contributions | `Sections/01_Introduction.tex`, `sec:introduction` |
| Prior work and positioning | `Sections/02_Related_Work.tex`, `sec:related_work` |
| Empirical SOCTRA data, features and classifier rates | `Sections/03_SOCTRA_Triage.tex`, `sec:soctra_triage` |
| Organization, policies, equations, outcomes | `Sections/04_HLS_SOC_Model.tex`, `sec:hls_soc_model` |
| Confirmatory preregistration and V3 protocol | `Sections/05_HLS_SOC_Experiments.tex`, `sec:soc_experimental_design` |
| Coupling and evidence boundary | `Sections/06_Integrated_Framework.tex`, `sec:integrated_framework` |
| Quantitative findings | `Sections/07_Integrated_Results.tex`, `sec:integrated_results` |
| Interpretation, limitations, external validity | `Sections/08_Discussion.tex`, `sec:discussion` |
| Takeaways | `Sections/09_Conclusions.tex`, `sec:conclusions` |

## D. Scientific synopsis

The paper is titled **“SOCTRA-Assisted Triage and Adaptive Work Selection in a Shared-Queue Security Operations Center: A Confirmatory Simulation Study.”** It links fixed, empirically evaluated SOCTRA standardized-label escalation operating points to a *synthetic* downstream SOC. Its central question is whether a workload-adaptive supervisor switching between competence-aware D1 and least-predicted-slack P1 can improve the full-horizon synthetic competence-and-punctuality outcome over either fixed rule under specified overload pulses.

The New Model has one logical queue, five juniors eligible for ordinary investigations, and three seniors eligible for ordinary and specialized work. A SOCTRA recommendation is accepted automatically and leads to exactly one investigation. There is no sequential L1-to-L2 handoff, second investigation, late transfer, reopening, or human override. Senior capacity is shared across ordinary and specialized work. The paper explicitly says this is a simulation hypothesis, not a reconstruction or validation of GMV-CERT.

Contributions claimed in Section 1: (1) explicit single-investigation shared-queue model connecting recommendations, synthetic need/difficulty, heterogeneous eligibility/competence/service; (2) preregistered paired comparison of D1, P1 and HLS-B across two pulses and three fixed SOCTRA operating points; (3) phase and senior-workload mechanism analysis. These contributions are bounded to the stated simulated setting.

Evidence has two distinct layers: SOCTRA classifier rates derive from historical GMV-CERT data and standardized analyst-decision labels; all HLS organization, workload, task characteristics, competence values, service, route outcomes generated from fixed rates, and policy outcomes are synthetic or stipulated. These rates are not per-alert predictions replayed on operational records. The label prevalence is only a proxy for specialist need.

## E. Section-by-section summary

1. **Introduction** (`sec:introduction`): explains rare positive escalation labels, classification/workload interaction, research gap, New Model boundary, research question and three contributions. Reports primary result and explicitly limits claims to synthetic model outcomes.
2. **Related Work** (`sec:related_work`): reviews SOC triage, human workload in other fields, heterogeneous work organization/adaptive policies, and positions the gap. Includes `tab:related_work_comparison`.
3. **AI-Assisted Alert Triage** (`sec:soctra_triage`): describes GMV-CERT historical source (24 monitored projects, 63,410 cleaned alerts), chronological evaluation, A (1,030 intrinsic features) and C (six temporal-context features over preceding six hours), label standardization, classifiers, cost metrics and selected operating points. This section covers classifier evidence, not HLS service validation.
4. **Organization of the Shared-Queue SOC Team** (`sec:hls_soc_model`): states assumptions; one investigation; synthetic effort, service and competence; D1/P1/WAPS rules; deadline and R/N/SLA definitions.
5. **Confirmatory and Supplementary Experimental Design** (`sec:soc_experimental_design`): fixed confirmatory protocol, workload profiles, paired seed unit and tests; separate V3 load-response protocol and exploratory interpretation.
6. **Integrated SOCTRA–HLS Framework** (`sec:integrated_framework`): explains mapping from empirical classifier rates to synthetic recommendations, capacity pressure, estimands, and separation of real-data and synthetic components; Figure `fig:framework`.
7. **Confirmatory and Supplementary Results** (`sec:integrated_results`): primary IUT, full 6-cell R/N and SLA tables, Holm-adjusted secondary contrasts, phase cohorts, queue/senior-work summaries, validity and V3 sensitivity.
8. **Discussion** (`sec:discussion`): interprets conditional result, distinction between R/N and SLA, workload effects, V3 map and prior work; lists external-validity limitations.
9. **Conclusions** (`sec:conclusions`): repeats scoped New Model finding, phase complementarity and supplementary pattern; emphasizes synthetic R/N and need for validation before operational use.

## F. Definitions and notation

- `Y_a ∈ {0,1}`: simulated reference specialist-need indicator; based on `q_a ≥ q_0`, with `q ~ Beta(2,2)`, `q_0=0.9789151`, matching proxy prevalence `π=19/14,449≈0.001315`.
- `R_a ∈ {0,1}`: sampled SOCTRA route recommendation. `R=1` creates one specialized task; `R=0` one ordinary task. Policies do not observe `Y`, confusion category, or individual difficulty.
- `p_D=P(R=1|Y=1)` and `p_FA=P(R=1|Y=0)`. Fixed standardized-label A+C values: LightGBM `(0.8421, 0.0450)`, LSEnsemble `(0.8421, 0.0743)`, Bayesian MLP `(0.7042, 0.0154)`.
- Difficulty/effort: `W(q)=1+β(q−0.5)`, `β=1`; effort has unconditional mean one work unit. Service time is `T_ia=b_{level,k} u_{ik} W(q_a)`. Base times, individual factors and competence profiles are synthetic configuration inputs.
- Modeled competence `c_ik` is independent of speed and assignment route. Timely completed task quality proxy is `c_ik(1−0.35q_a)`; it is not investigative accuracy.
- D1: decentralized competence- and urgency-aware selection with local analyst decisions and eligibility/scarcity/tie-break considerations. P1: eligible task with least predicted post-service slack `σ_ia(t)=d_a−t−T̂_ia`. Both share trace, forecasts, roster and constraints; active work is non-preemptive.
- WAPS/HLS-B: starts in D1 and switches between unchanged D1 and P1. Four-hour trailing arrival-rate estimate; pressure `ρ̂=λ̂_w/μ_shared`, with `μ_shared=31.4022239 alerts/h`. Enter P1 at `ρ̂≥1.20`, return to D1 at `ρ̂≤1.05`, hysteresis in between. This is not online learning or queue-length feedback.
- Deadlines from arrival: CRITICAL 1 h, HIGH 4 h, MEDIUM 12 h. Evaluation cutoff 336 h; arrivals admitted in `[0,168)` h. No preemption; overdue work stays eligible.
- Primary outcome: `R/N = (1/N) Σ I(T_fin≤d_a) I(T_fin≤336) c_a(1−0.35q_a)`. All admitted alerts remain in denominator; late/pending contribute zero. Raw SLA is fraction of all arrivals completed by deadline and cutoff.

## G. Quantitative results to preserve

### Confirmatory campaign (primary source: `Sections/07_Integrated_Results.tex`, Tables `tab:rn-means`, `tab:sla-means`, `tab:secondary-contrasts`)

| Profile and classifier | Mean R/N D1 | P1 | HLS-B | Raw SLA D1 / P1 / HLS-B (%) |
|---|---:|---:|---:|---|
| 4.5× / 24 h, LightGBM A+C (primary) | .5844 | .5886 | .6153 | 84.67 / **90.23** / 90.07 |
| 4.5× / 24 h, LSEnsemble A+C | .5848 | .5902 | .6161 | 84.65 / **90.25** / 90.06 |
| 4.5× / 24 h, Bayesian MLP A+C | .5841 | .5873 | .6145 | 84.70 / **90.26** / 90.05 |
| 4× / 48 h, LightGBM A+C | .5161 | .5225 | .5421 | 74.29 / **79.20** / 78.93 |
| 4× / 48 h, LSEnsemble A+C | .5172 | .5231 | .5417 | 74.43 / **79.14** / 78.83 |
| 4× / 48 h, Bayesian MLP A+C | .5171 | .5214 | .5420 | 74.47 / **79.16** / 78.97 |

- Design: `2 profiles × 3 classifiers × 3 policies × 100 paired seeds = 1,800 policy episodes`; the inferential unit is a paired seed block, not each alert or each policy episode as independent samples. Same marked trace across policies within a block.
- Primary HLS-B−D1 R/N `+0.03094`, paired 95% t CI `[0.02910,0.03277]`, one-sided `p=4.36×10⁻⁵⁶`; HLS-B−P1 `+0.02677`, CI `[0.02602,0.02751]`, `p=4.86×10⁻⁸⁷`. IUT passes. Five secondary joint comparisons pass Holm; exact values are in `tab:secondary-contrasts`.
- HLS-B has the highest mean R/N in all six confirmatory cells. P1 has highest raw SLA in all six. No confirmatory task remains pending at hour 336; non-punctual tasks completed late.
- Phase table `tab:phase-rn`: in 4.5× profile, baseline D1/HLS-B tie at .6799 vs P1 .6307; pulse D1 .4694, P1 .5419, HLS-B .5438; recovery D1 .6683, P1 .6221, HLS-B .6663. For 4× profile pulse D1 .4252, P1 .4659, HLS-B .4688; recovery .6540/.6061/.6510. These phase cohorts are explanatory, not additional confirmatory families.
- Primary-profile HLS-B peak queue ~243, utilization ~99.6%, mean 2.18 mode changes and 20.9 h in P1 mode. Approximate HLS-B senior service: LightGBM 200.1 ordinary/22.8 specialized h; LSEnsemble 188.7/37.1 h; Bayesian MLP 212.1/8.3 h. Synthetic workload only.

### Supplementary V3 sensitivity (separate from confirmation)

- Frozen V3 protocol in `Supplementary/Operating_Regimes_V3/SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3.md`; machine-readable config/results in matching `...V3.json`; aggregate cell data in `operating_regime_cell_summaries.csv`.
- 24 conditions: 4 stationary loads (1, 2.5, 3, 3.5×) plus 20 pulses (2.5–4.5× × 4/8/12/24 h), 100 paired seeds × 3 policies = **7,200 episodes**. LightGBM A+C only, new seed IDs 900000101–900000200. All per-cell intervals are pointwise/exploratory and unadjusted.
- Stationary 3.5× (`ρ≈1.005`) R/N means D1 .5664, P1 .5561, HLS-B .5715; paired HLS-B−D1 +.00506 `[.00314,.00697]`; HLS-B−P1 +.01538 `[.00572,.02505]`. Raw SLA D1 80.61%, P1 81.62%, HLS-B 81.53%. Near-load contrast distribution-sensitive; paper notes HLS-B−P1 positive in 51/100 seed blocks, paired median +.00402.
- Across 20 pulse cells, R/N mean leader: HLS-B alone 9, D1 alone 2, D1/HLS-B tie 9, P1 alone 0; pointwise separated from both alternatives in 7 cells. Raw SLA: P1 leads 17, all policies tie at 1.000 in 3. These are descriptive grid counts, not universal operating boundaries.
- Stationary 4×/4.5× cases were omitted for computational tractability before outcome inspection, per V3 protocol and interpretive note. Pulse peaks up to 4.5× remain included. Do not claim stationary conditions crossed WAPS 1.20 trigger: stationary maximum is `ρ≈1.005`.

## H. Figures and purpose

| Figure file | LaTeX label / section | Purpose |
|---|---|---|
| `soctra_context_task_comparison.pdf` | `fig:soctra_context_task`, §3 | LightGBM balanced accuracy with intrinsic A vs A+C context for SOCTRA tasks. |
| `soctra_hls_integrated_architecture.pdf` | `fig:framework`, §6 | Empirical SOCTRA rates feeding a synthetic single queue, five juniors/three seniors, one investigation. |
| `soctra_hls_confirmatory_primary.pdf` | `fig:primary-outcomes`, §7 | Primary LightGBM confirmatory R/N and raw SLA by policy for two pulse profiles. |
| `soctra_hls_phase_complementarity.pdf` | `fig:phase-complementarity`, §7 | R/N by baseline, pulse and recovery arrival cohort; illustrates complementarity, not phase-wise dominance. |
| `soctra_hls_senior_workload.pdf` | `fig:senior-workload`, §7 | HLS-B senior hours on ordinary vs specialized tasks under LightGBM. |
| `soctra_hls_new_model_stationary_load_response.pdf` | `fig:stationary-load-response`, §7/V3 | Stationary load curves and paired contrasts, capacity reference. |
| `soctra_hls_new_model_pulse_operating_regimes.pdf` | `fig:pulse-operating-regimes`, §7/V3 | Pulse duration/intensity mean R/N leader and pointwise separation map. |

Figure source/data files, where available, live in `Supplementary/Operating_Regimes_V3/`; the confirmatory PDF figure is reported alongside manuscript tables and confirmatory artifacts referenced in the paper/repository, not reconstructed from V3.

## I. Exact evidence provenance and reproducibility boundary

- SOCTRA empirical source described in §3: GMV-CERT historical decisions, 24 projects, 63,410 cleaned alerts, chronological train/test evaluation in the SOCTRA study. SOCTRA produces aggregate standardized-label operating rates; paper cites `Lazaro2026SOCTRA` in `refs.bib`. This paper does not replay those source alerts in HLS.
- Confirmatory HLS: §5 names frozen protocol `SOC_SHARED_QUEUE_WAPSB_CONFIRMATORY_V1`, configuration SHA-256 `82360f54bf51b28c2ef6409f263e8bfe2cce0aa44c9e0a40c3e172f10ddd999`, seeds 202612010001–202612010100, bootstrap seed 9102026; six condition blocks, matched traces. §7 reports all checks passed. The data-availability text points to repository commit `322e014b...` and says code/config/protocol/primary synthetic results are available there. The present local paper folder itself is untracked and the corresponding confirmatory raw artifacts are not among the enumerated New Model folder files; before changing numeric claims, retrieve and verify those source artifacts at the cited reproducibility location.
- V3: exact local protocol, config, seed-level outcomes, cell CSV, validation records and source fingerprints are packaged under `Supplementary/Operating_Regimes_V3/`. JSON says 7,200 expected and actual episodes, checks pass, one investigation per admitted alert checked; shard paths recorded in it point to `/private/tmp/...` and are machine-local, so rely on the bundled JSON/CSV and fingerprints rather than assuming those absolute shard paths exist.
- Historical/source traceability is also documented locally in `studies/soc_triage_hls_integration_synthesis/SOCTRA_ORIGINAL_DATASET_TRACEABILITY_AUDIT.md`; treat that as a separate audit and inspect it for claims involving dataset provenance.
- The PDF `main.pdf` was present but no PDF renderer/metadata utility was available during this context capture; its presence is confirmed, not its visual quality or source-to-PDF identity.

## J. Limitations, discrepancies, and claims to avoid

### Explicit scientific limits

- Synthetic HLS arrivals/timing, class mix, severity timing, need proxy, routing realizations, roster, always-on 24×7 calendar, service rates, competence and difficulty; no empirical human correctness or actual service-time estimate.
- Historical standardized escalation label is not objective ground truth for specialist need; automatic acceptance is assumed, not measured.
- No L1-to-L2 sequential workflow, no reporting simulation, no human override, no workload/quality learning; single task per alert and non-preemptive service.
- R/N is a synthetic competence/difficulty and punctuality composite, not accuracy. P1's SLA advantage is material; do not imply HLS-B wins on every endpoint.
- Statistical intervals condition on fixed inputs and do not propagate model or SOCTRA-rate uncertainty. V3 pointwise intervals are exploratory, not multiplicity-controlled.
- No universal optimal policy, deployment recommendation, real-SOC performance guarantee, or GMV-CERT validation/endorsement.

### Version checks

- New Model consistency check passes for the requested defining properties: one shared logical queue; five juniors and three seniors; one investigation per alert; triage before synthetic assignment; partially specialized eligibility (seniors do both); D1/P1/HLS-B comparison; R/N; 1,800 confirmatory and 7,200 V3 episodes; separation of empirical SOCTRA from synthetic HLS.
- I did not find an Old Model result embedded in the current New Model narrative. Section 1 explicitly says it is not comparable to the former two-stage model. Old Model material remains separately present in the neighboring directory and should not be copied into this article without explicit instruction.
- The current `main.tex` data-availability statement cites commit `322e014b...`, while local HEAD is `21682c3...`; additionally the paper directory is untracked. This is a provenance/version-control discrepancy, not a scientific inconsistency. Confirm the cited commit and source artifacts before treating the PDF or local folder as a versioned baseline.
- The local V3 JSON contains absolute `/private/tmp/...` shard paths; they may not resolve on another machine. Bundled outcomes, CSV and hashes are the portable audit material.
- The paper's author/funding/ethics/consent/conflict statements remain “to be confirmed” in `main.tex`; they are editorial submission items, not resolved here.

## K. Future revision protocol

For every requested paper change:

1. Read this context first, then check current branch, HEAD, `git status`, and diffs; preserve all user changes and never assume the context note matches newer files.
2. Read the affected `.tex`, relevant cross-referenced sections, `main.tex`, and any referenced tables/figures/bibliography before editing. Resolve New Model paths explicitly; do not use Old Model as a source unless asked.
3. For numerical or experimental claims, use the original confirmatory/V3 protocol, configuration, raw/seed-level results and validation records as source of truth. Keep confirmatory outcomes separate from supplementary outcomes. Do not alter numbers without supporting artifacts.
4. Preserve the distinction between empirical SOCTRA classifier evidence and synthetic HLS organizational hypotheses/outcomes. Never attribute the synthetic organization, validation, or findings to GMV-CERT.
5. Do not add universal superiority, actual investigative accuracy, field performance, deployment readiness, or causal mechanism claims beyond the evidence. State R/N and SLA separately.
6. Preserve the MDPI class/template and Overleaf-compatible relative file references. Keep assets and bibliography in the manuscript package and verify cross-references/build when a future edit request calls for it.
7. Preserve pending local work. Do not overwrite existing files, run experiments, commit, or push unless the user explicitly requests those actions.
8. After approved changes, update this context from the changed sources and verified result artifacts; the current LaTeX and verified evidence supersede any stale statement here.
