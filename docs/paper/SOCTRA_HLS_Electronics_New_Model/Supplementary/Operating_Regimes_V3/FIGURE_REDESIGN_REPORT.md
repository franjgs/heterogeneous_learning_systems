# V3 stationary and pulse figure redesign

## Inputs and provenance

The figures were regenerated from the archived V3 seed-level JSON and cell-summary CSV, not from PDF-extracted values:

- `SOC_NEW_MODEL_OPERATING_REGIMES_SUPPLEMENT_V3.json` — SHA-256 `72ebf6d7ded27b482ee0823b1b4aeb82e54985d83654b3224cb30df0efc5e79e`.
- `operating_regime_cell_summaries.csv` — SHA-256 `d635ea5aab144db94b388f61b5c7299721770d03561bd8f9f40c5720080475b5`.
- The archived simulation validation remains all-pass: 7,200 policy episodes, 24 cells, 100 paired seed blocks per cell, four merged shards, and common traces across the three policies.
- The original V3 figure renderer was not changed. Its hash matches the archived provenance: `3a7d62860a726d4622ac4b4c9ae86e21e95e36a0793a0cfee5c3e3d2f8d40281`.

The reproducible presentation renderer is `render_operating_regimes_publication.py`. It verifies the CSV against the JSON, recalculates seed-level marginal and paired intervals, checks the archived winner and separation flags, and does not write to either source file. No simulation was run. Policy IDs remain D1/P1/HLS-B in the archived data; figures display CUAS/DOS/WAPS.

## Visual decisions

**Figure 7** uses only the four measured stationary loads, as unconnected points with marginal two-sided 95% t intervals in panel (a). Panel (b) shows paired WAPS−CUAS and WAPS−DOS mean differences with paired 95% t intervals and a zero reference. The short load labels are paired with the source ρ values in the caption. The caption distinguishes marginal from paired intervals and states that they are pointwise and exploratory.

**Figure 8** is a white 4×5 matrix. Each outlined cell names its mean leader; CUAS/WAPS ties are explicit, broken across two centered lines to avoid touching adjacent cells. A separate filled dot marks only a single leader separated from both alternatives by the original pointwise paired-interval rule. No means are printed inside cells; no hatching, shading, gradients, or trigger line are used. The caption distinguishes numerical ties (tolerance 1e−12) from cells not separated by the interval rule.

Both figures are vector PDF/SVG, use embedded DejaVu Sans TrueType fonts, and retain the existing basenames. The PDFs contain vector drawing objects and no raster images. The article and supplementary copies are byte-identical.

## Numerical validation

The redesigned pulse map exactly reproduces the archived/Table 9 summaries:

| Check | Recomputed |
|---|---:|
| Mean R/N leader: CUAS only | 2/20 |
| Mean R/N leader: DOS only | 0/20 |
| Mean R/N leader: WAPS only | 9/20 |
| Numerical CUAS/WAPS ties (1e−12) | 9/20 |
| Single mean leader separated from both alternatives by the pointwise 95% rule | 7/20 |
| Raw SLA leader: DOS only | 17/20 |
| Raw SLA all-policy numerical ties | 3/20 |

At 3.5× stationary load, WAPS−DOS has a positive mean difference, but only 51 of 100 paired seed differences are positive. This remains reported in the manuscript text; the figure does not add a seed-win count or imply typical-seed dominance. This is distinct from the pointwise mean confidence interval.

`figure_redesign_validation.json` contains source and output hashes, all cell labels, load coordinates, paired interval status and the recomputed leader counts. Output SHA-256:

| Artifact | SHA-256 |
|---|---|
| `soctra_hls_new_model_stationary_load_response.pdf` | `8d0f9be17cb905694796ad66f921e045f2e5f000a3909907d774a497e7a0a965` |
| `soctra_hls_new_model_stationary_load_response.svg` | `0a14199187571815c269cb2b089295eb7db64a8bdf2ec9f426d771c9ec005252` |
| `soctra_hls_new_model_pulse_operating_regimes.pdf` | `acfd0fdd417e381a51f780f27b5ecabd600867b5ded458b1df80dd87283615bd` |
| `soctra_hls_new_model_pulse_operating_regimes.svg` | `2f1c973c7f814f7e8a88d9605ca3eff339f9b4110010f71d810096574002cbca` |

## Reproduction and manuscript rendering

Environment: Python 3.11.9, Matplotlib 3.10.0, SciPy 1.13.1. Regenerate and install both copies with:

```sh
MPLCONFIGDIR=/tmp/soctra_mplconfig python docs/paper/SOCTRA_HLS_Electronics_New_Model/Supplementary/Operating_Regimes_V3/render_operating_regimes_publication.py \
  --output-dir /tmp/soctra_v3_redesigned_figures \
  --validation-output docs/paper/SOCTRA_HLS_Electronics_New_Model/Supplementary/Operating_Regimes_V3/figure_redesign_validation.json \
  --install
```

The full manuscript compiled in an isolated copy with pdfLaTeX and BibTeX (four pdfLaTeX passes); it has 29 pages, resolved citations/references, and no overfull-box warnings. Figure 7 was reviewed on page 23 and Figure 8 on page 24 at the inserted near-text width. The final-page header reads “29 of 29.” Remaining log warnings are the existing MDPI `fancyhdr` head-height warning and small-size `wasy` font-shape fallback. The repository's pre-existing modified `main.pdf` was left untouched; the inspected compilation is `/tmp/soctra_hls_v3_redesign_compile/main.pdf`.
