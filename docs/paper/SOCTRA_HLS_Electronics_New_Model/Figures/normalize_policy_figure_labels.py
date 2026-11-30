"""Replace legacy policy labels in existing vector figures, preserving data.

The policy IDs in simulation data remain D1/P1/HLS-B. This presentation-only
step maps those IDs to CUAS/DOS/WAPS in figure labels. The V3 figures are first
rendered from their frozen JSON by the original renderer; this script then
changes only PDF text spans and SVG text labels.
"""
from __future__ import annotations

from pathlib import Path
import re

import fitz

ROOT = Path(__file__).resolve().parents[1]
FIGURES = ROOT / "Figures"
V3 = ROOT / "Supplementary/Operating_Regimes_V3"

SIMPLE_PDFS = (
    "soctra_hls_confirmatory_primary.pdf",
    "soctra_hls_phase_complementarity.pdf",
    "soctra_hls_senior_workload.pdf",
)
V3_PDFS = (
    "soctra_hls_new_model_stationary_load_response.pdf",
    "soctra_hls_new_model_pulse_operating_regimes.pdf",
)
DIAGRAM_PDF = "soctra_hls_integrated_architecture.pdf"
ALIASES = {"D1": "CUAS", "P1": "DOS", "HLS-B": "WAPS"}


def _rgb(color: int) -> tuple[float, float, float]:
    return ((color >> 16 & 255) / 255, (color >> 8 & 255) / 255,
            (color & 255) / 255)


def _replace_pdf_text(path: Path, substitutions: dict[str, str],
                      fill=(1.0, 1.0, 1.0)) -> None:
    doc = fitz.open(path)
    changed = 0
    for page in doc:
        pending = []
        for block in page.get_text("dict")["blocks"]:
            for line in block.get("lines", []):
                for span in line["spans"]:
                    old = span["text"]
                    new = substitutions.get(old)
                    if new is not None:
                        rect = fitz.Rect(span["bbox"])
                        # A small inset keeps surrounding vector rules intact.
                        rect.x0 += .15; rect.x1 -= .15
                        rect.y0 += .1; rect.y1 -= .1
                        page.add_redact_annot(rect, fill=fill, cross_out=False)
                        pending.append((span, new))
        if pending:
            page.apply_redactions(images=0, graphics=0)
            for span, new in pending:
                x0, _, x1, _ = span["bbox"]
                size = float(span["size"])
                font = "hebo" if "Bold" in span["font"] or "bold" in span["font"] else "helv"
                width = fitz.get_text_length(new, fontname=font, fontsize=size)
                baseline = span["origin"][1]
                page.insert_text(( (x0 + x1 - width) / 2, baseline), new,
                                 fontname=font, fontsize=size,
                                 color=_rgb(span["color"]), overlay=True)
                changed += 1
    if changed == 0:
        raise ValueError(f"No target labels found in {path}")
    tmp = path.with_suffix(".normalized.pdf")
    doc.save(tmp, garbage=4, deflate=True)
    doc.close()
    tmp.replace(path)
    print(f"{path.relative_to(ROOT)}: replaced {changed} vector text spans")


def _replace_v3_svg(path: Path) -> None:
    text = path.read_text(encoding="utf-8")
    old_text = text
    for old, new in (
        ("HLS-B − D1", "WAPS − CUAS"),
        ("HLS-B − P1", "WAPS − DOS"),
        ("P1 − D1", "DOS − CUAS"),
        ("D1 = HLS-B", "CUAS = WAPS"),
    ):
        text = text.replace(old, new)
    # Standalone text tokens; avoid changing internal identifiers in metadata.
    text = re.sub(r">D1<", ">CUAS<", text)
    text = re.sub(r">P1<", ">DOS<", text)
    text = re.sub(r">HLS-B<", ">WAPS<", text)
    if text == old_text:
        raise ValueError(f"No legacy labels found in {path}")
    path.write_text(text, encoding="utf-8")
    print(f"{path.relative_to(ROOT)}: updated SVG text labels")


def main() -> None:
    for name in SIMPLE_PDFS:
        _replace_pdf_text(FIGURES / name, ALIASES)
    _replace_pdf_text(FIGURES / DIAGRAM_PDF,
                      {"D1 / P1 / HLS-B": "CUAS / DOS / WAPS"},
                      fill=(.952941, .968627, .984314))
    for name in V3_PDFS:
        substitutions = {
            "D1": "CUAS", "P1": "DOS", "HLS-B": "WAPS",
            "D1 = HLS-B": "CUAS = WAPS",
            "HLS-B − D1": "WAPS − CUAS",
            "HLS-B − P1": "WAPS − DOS",
            "P1 − D1": "DOS − CUAS",
        }
        _replace_pdf_text(FIGURES / name, substitutions)
        _replace_pdf_text(V3 / name, substitutions)
    for name in V3_PDFS:
        svg = V3 / name.replace(".pdf", ".svg")
        _replace_v3_svg(svg)


if __name__ == "__main__":
    main()
