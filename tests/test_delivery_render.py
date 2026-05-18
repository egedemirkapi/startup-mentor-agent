from mentor.delivery.render import render_html


def test_renders_survivor_card():
    data = {
        "items_ingested": 100,
        "ideas_generated": 12,
        "killed_saturation": 4,
        "killed_frontier": 5,
        "killed_b2b": 1,
        "survivors": [{
            "idea": {
                "title": "SOX evidence platform for FIS banks",
                "problem": "Compliance teams drown",
                "saturation_tier": "GREEN",
                "funded_competitor_count": 0,
                "demand_tier": "A",
                "framework_lens": "Moore — beachhead",
            },
            "strategy": {
                "verdict": "GO",
                "positioning": "Unlike Acme [C1], we...",
                "icp_detail": "VP Compliance @ FIS-regulated banks",
                "distribution_wedge": "Big-4 partnerships",
                "first_ten_customers": "10 named banks",
                "pricing_hypothesis": "$60-120K ACV",
                "six_month_milestones": "M1 ... M3",
                "what_would_have_to_be_true": "1. ...",
                "key_risks": "1. ...",
            },
            "competitors": [{
                "citation_id": "C1", "name": "Acme", "url": "https://acme.com",
                "funding_stage": "Series B",
            }],
            "demand_signals": [{
                "citation_id": "D1", "signal_type": "rfp",
                "url": "https://gov/rfp", "tier": "S",
            }],
        }],
        "killed_examples": [{
            "title": "AI SDR tool",
            "gate": "saturation",
            "reason": "5 funded competitors",
        }],
        "no_survivor_explanation": "",
    }
    html = render_html(data)
    assert "SOX evidence platform" in html
    assert "verdict-GO" in html
    assert "Acme" in html
    assert "C1" in html
    assert "AI SDR tool" in html  # killed example shown


def test_renders_no_survivors():
    data = {
        "items_ingested": 50,
        "ideas_generated": 5,
        "killed_saturation": 2,
        "killed_frontier": 3,
        "killed_b2b": 0,
        "survivors": [],
        "killed_examples": [],
        "no_survivor_explanation": "All ideas died at frontier-lab gate this week.",
    }
    html = render_html(data)
    assert "No survivors" in html
    assert "frontier-lab gate" in html
