"""Render-pipeline smoke test. Builds a fake digest and renders HTML+PDF."""
from pathlib import Path

from mentor.delivery.render import render_html, render_pdf

DATA = {
    "items_ingested": 50,
    "ideas_generated": 4,
    "killed_saturation": 1,
    "killed_frontier": 1,
    "killed_b2b": 1,
    "survivors": [{
        "idea": {
            "title": "SOX evidence platform for FIS-regulated banks",
            "problem": "Compliance teams drown in quarterly evidence collection.",
            "saturation_tier": "GREEN",
            "funded_competitor_count": 0,
            "demand_tier": "A",
            "framework_lens": "Moore — beachhead segment (tier-2 US banks).",
        },
        "strategy": {
            "verdict": "GO_WITH_CAVEATS",
            "positioning": "For VP Compliance at US regional banks, X is the audit "
                           "evidence platform that auto-collects quarterly artifacts, "
                           "unlike AuditBoard [C1] which is a generic GRC layer.",
            "icp_detail": "VP Compliance + Director Internal Audit at $5-50B AUM US banks.",
            "distribution_wedge": "Big-4 audit firm partnerships [D1].",
            "first_ten_customers": "Top-10 tier-2 NYSE-listed US regional banks "
                                   "with prior SOX deficiency reported in 10-K.",
            "pricing_hypothesis": "$60-120K/yr ACV anchored to AuditBoard [C1].",
            "six_month_milestones": "M1 (mo 4): 10 paying design partners @ $30K = $300K ARR.",
            "what_would_have_to_be_true": "1. Banks have $60K+ discretionary budget; "
                                           "2. Big-4 partnership accessible; "
                                           "3. Workday integration via API exists.",
            "key_risks": "1. AuditBoard ships this feature | mitigation: focus on a "
                          "narrower vertical (FIS banks vs. all GRC).",
        },
        "competitors": [{
            "citation_id": "C1", "name": "AuditBoard",
            "url": "https://auditboard.com", "funding_stage": "Series E",
        }],
        "demand_signals": [{
            "citation_id": "D1", "signal_type": "rfp",
            "url": "https://example-bank.gov/rfp", "tier": "S",
        }],
    }],
    "killed_examples": [
        {"title": "AI SDR tool", "gate": "saturation",
         "reason": "5 funded competitors detected"},
        {"title": "AI dating coach", "gate": "B2B",
         "reason": "consumer/SMB language detected"},
    ],
    "no_survivor_explanation": "",
}

html = render_html(DATA)
output_dir = Path("output")
output_dir.mkdir(exist_ok=True)
(output_dir / "smoke.html").write_text(html, encoding="utf-8")
print(f"HTML written: {(output_dir / 'smoke.html').resolve()} ({len(html)} chars)")

pdf_path = output_dir / "smoke.pdf"
render_pdf(html, pdf_path)
print(f"PDF written: {pdf_path.resolve()} ({pdf_path.stat().st_size} bytes)")
