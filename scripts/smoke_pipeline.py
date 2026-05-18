"""End-to-end pipeline smoke test with mocked Claude responses.

Verifies wiring against the REAL Intel Pipeline DB but with:
  - Claude messages.create mocked (returns canned ideas + death-test verdicts
    + web-search-shaped competitor/demand results + strategies)
  - Resend mocked

No external network calls. Useful for confirming the pipeline still works
after refactors.
"""
import asyncio
import json
import logging
import os
from pathlib import Path
from unittest.mock import MagicMock, patch

from mentor.db.session import get_engine, init_db
from mentor.pipeline import run_pipeline

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("smoke")


CANNED_IDEAS = {
    "ideas": [
        {
            "title": "SOX evidence ingestion for FIS-regulated banks",
            "problem": "Quarterly SOX 404 evidence collection drains compliance teams.",
            "icp": "VP Compliance + Director Internal Audit at $5-50B AUM US banks",
            "current_solutions": "AuditBoard + manual Excel + email threads",
            "why_now": "Long-context models can read audit packs end-to-end",
            "framework_lens": "Moore — single beachhead segment",
            "wedge": "Workday + FIS integration for tier-2 banks",
        },
        {
            "title": "AI meeting notetaker for sales teams",  # saturation kill
            "problem": "Sales teams forget action items",
            "icp": "AEs at SMB SaaS",
            "current_solutions": "manual notes",
            "why_now": "speech-to-text good enough",
            "framework_lens": "Hormozi — wide demand",
            "wedge": "AE workflow",
        },
        {
            "title": "Agent control layer for devs",  # frontier-lab kill
            "problem": "Devs need to orchestrate AI agents",
            "icp": "platform engineers at F500 tech companies",
            "current_solutions": "scripts",
            "why_now": "agents are now real",
            "framework_lens": "Andreessen — software eats the world",
            "wedge": "platform teams",
        },
        {
            "title": "AI dating coach app",  # B2B kill
            "problem": "Singles need help on apps",
            "icp": "individual consumers on dating apps",
            "current_solutions": "Reddit advice",
            "why_now": "personalised LLM coaching",
            "framework_lens": "PG — make something people want",
            "wedge": "consumer mobile app store",
        },
    ]
}


def _block(block_type: str, **fields) -> MagicMock:
    b = MagicMock()
    b.type = block_type
    for k, v in fields.items():
        setattr(b, k, v)
    return b


def _search_block(urls: list[str]) -> MagicMock:
    items = []
    for u in urls:
        item = MagicMock()
        item.type = "web_search_result"
        item.url = u
        item.title = u
        items.append(item)
    return _block("web_search_tool_result", content=items)


def _text_resp(text: str) -> MagicMock:
    resp = MagicMock()
    resp.content = [_block("text", text=text)]
    return resp


def _search_resp(urls: list[str], text: str) -> MagicMock:
    resp = MagicMock()
    resp.content = [_search_block(urls), _block("text", text=text)]
    return resp


def fake_anthropic_client() -> MagicMock:
    client = MagicMock()

    def _create(**kwargs):
        system = kwargs.get("system", "") or ""
        messages = kwargs.get("messages", [])
        tools = kwargs.get("tools") or []
        user_msg = messages[0]["content"] if messages else ""

        # Web-search-tool branches (no system prompt, instructions in user msg)
        if tools and any(t.get("name") == "web_search" for t in tools):
            ul = user_msg.lower()
            # Saturation: competitor search
            if "researching saturation" in ul:
                if "meeting notetaker" in ul:
                    urls = [f"https://notetaker{n}.com" for n in
                            ["otter", "fireflies", "fathom", "fellow", "tldv"]]
                    comps = [
                        {"name": f"Notetaker {n}", "url": u, "what_they_do": "AI notes",
                         "funding_stage": "Series B", "funding_amount": "$30M"}
                        for n, u in zip(["Otter", "Fireflies", "Fathom", "Fellow", "Tldv"], urls)
                    ]
                    return _search_resp(urls, json.dumps({"competitors": comps}))
                if "sox" in ul or "audit evidence" in ul:
                    urls = ["https://auditboard.com"]
                    comps = [{
                        "name": "AuditBoard", "url": "https://auditboard.com",
                        "what_they_do": "GRC platform",
                        "funding_stage": "Series E", "funding_amount": "$170M",
                    }]
                    return _search_resp(urls, json.dumps({"competitors": comps}))
                # Default — no competitors found
                return _search_resp([], json.dumps({"competitors": []}))
            # Demand: signal search
            if "validating demand" in ul:
                if "sox" in ul:
                    urls = ["https://bank.example/rfp/2026", "https://g2.com/auditboard"]
                    signals = [
                        {"signal_type": "rfp", "url": "https://bank.example/rfp/2026",
                         "evidence_snippet": "RFP for SOX evidence platform",
                         "tier": "S", "tier_reason": "direct paid intent"},
                        {"signal_type": "review", "url": "https://g2.com/auditboard",
                         "evidence_snippet": "wish it auto-collected evidence",
                         "tier": "A", "tier_reason": "verified unmet need"},
                    ]
                    return _search_resp(urls, json.dumps({"signals": signals}))
                return _search_resp([], json.dumps({"signals": []}))
            return _search_resp([], "{}")

        # Non-search branches keyed by system-prompt content
        sys_lower = system.lower()
        if "nine mentors" in sys_lower:
            return _text_resp(json.dumps(CANNED_IDEAS))
        if "frontier-lab death test" in sys_lower:
            payload = json.loads(user_msg)
            title = payload["idea"].get("title", "").lower()
            if "agent control layer" in title:
                return _text_resp(json.dumps({
                    "frontier_lab_risk": "HIGH",
                    "frontier_lab_killed": True,
                    "frontier_lab_reasoning": "Claude Code / MCP cover this.",
                    "b2b_qualified": True,
                    "b2b_reasoning": "Enterprise dev tools.",
                }))
            if "dating" in title:
                return _text_resp(json.dumps({
                    "frontier_lab_risk": "LOW",
                    "frontier_lab_killed": False,
                    "frontier_lab_reasoning": "Frontier labs avoid consumer dating.",
                    "b2b_qualified": False,
                    "b2b_reasoning": "Consumer app, not enterprise.",
                }))
            return _text_resp(json.dumps({
                "frontier_lab_risk": "LOW",
                "frontier_lab_killed": False,
                "frontier_lab_reasoning": "Vertical regulated workflow.",
                "b2b_qualified": True,
                "b2b_reasoning": "Enterprise compliance buyer.",
            }))
        if "gtm strategy" in sys_lower:
            return _text_resp(json.dumps({
                "positioning": "For VP Compliance at US regional banks, X is the audit "
                              "evidence platform, unlike AuditBoard [C1].",
                "icp_detail": "VP Compliance at $5-50B AUM US banks.",
                "distribution_wedge": "Big-4 audit firm partnerships [D1].",
                "first_ten_customers": "10 named tier-2 banks with SOX deficiencies.",
                "pricing_hypothesis": "$60-120K ACV anchored to AuditBoard [C1].",
                "six_month_milestones": "M1: 10 paying design partners @ $30K.",
                "what_would_have_to_be_true": "1. Banks have budget. 2. Big-4 access.",
                "key_risks": "1. AuditBoard ships this | mitigation: narrower vertical.",
                "verdict": "GO_WITH_CAVEATS",
            }))
        return _text_resp("{}")

    client.messages.create.side_effect = _create
    return client


async def main() -> None:
    repo = Path(__file__).resolve().parent.parent
    os.chdir(repo)

    engine = get_engine(Path("data/mentor.db"))
    init_db(engine)

    intel_db = Path(os.getenv(
        "INTEL_DB_PATH",
        r"C:\Users\egede\ai-intel-pipeline\data\items.db"
    ))
    if not intel_db.exists():
        raise SystemExit(f"Intel DB not at {intel_db}")

    fake_client = fake_anthropic_client()

    fake_resend = MagicMock()
    fake_resend.api_key = ""
    fake_resend.Emails.send = MagicMock(
        side_effect=lambda payload: log.info(f"[FAKE RESEND] to={payload['to']} subj={payload['subject']}") or "fake-id"
    )

    os.environ["RESEND_API_KEY"] = "fake"

    with patch("mentor.pipeline.get_anthropic_client", return_value=fake_client), \
         patch("mentor.delivery.mailer.resend", fake_resend):
        result = await run_pipeline(
            mentor_engine=engine,
            intel_db_path=intel_db,
            hypothesis_model="claude-sonnet-4-6",
            deathtest_model="claude-haiku-4-5",
            strategy_model="claude-opus-4-7",
            search_model="claude-sonnet-4-6",
            ingest_window_days=7,
            ai_relevance_threshold=0.6,
            output_dir=Path("output"),
            email_to="egedemirkapi@gmail.com",
        )
    print("\n=== Pipeline result ===")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
