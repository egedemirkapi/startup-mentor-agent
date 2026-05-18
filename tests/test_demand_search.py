import json
from unittest.mock import MagicMock

import pytest

from mentor.demand.search import (
    DemandSignalRecord,
    aggregate_demand_tier,
    find_demand_signals,
)


def _mock_anthropic(*, search_urls: list[str], signals_json: list[dict]) -> MagicMock:
    client = MagicMock()
    resp = MagicMock()

    search_results = []
    for u in search_urls:
        item = MagicMock()
        item.type = "web_search_result"
        item.url = u
        item.title = u
        search_results.append(item)
    search_block = MagicMock()
    search_block.type = "web_search_tool_result"
    search_block.content = search_results

    text_block = MagicMock()
    text_block.type = "text"
    text_block.text = json.dumps({"signals": signals_json})

    resp.content = [search_block, text_block]
    client.messages.create.return_value = resp
    return client


@pytest.mark.asyncio
async def test_strips_hallucinated_urls():
    client = _mock_anthropic(
        search_urls=["https://gov/rfp"],
        signals_json=[
            {"signal_type": "rfp", "url": "https://gov/rfp",
             "evidence_snippet": "RFP for X", "tier": "S"},
            {"signal_type": "complaint", "url": "https://fake.invalid",
             "evidence_snippet": "made up", "tier": "A"},
        ],
    )
    recs = await find_demand_signals({"title": "X"}, client=client, model="m")
    assert len(recs) == 1
    assert recs[0].url == "https://gov/rfp"
    assert recs[0].tier == "S"


@pytest.mark.asyncio
async def test_invalid_signal_type_defaults_to_complaint():
    client = _mock_anthropic(
        search_urls=["https://r.com"],
        signals_json=[
            {"signal_type": "BOGUS_TYPE", "url": "https://r.com",
             "evidence_snippet": "x", "tier": "B"},
        ],
    )
    recs = await find_demand_signals({"title": "X"}, client=client, model="m")
    assert recs[0].signal_type == "complaint"


@pytest.mark.asyncio
async def test_invalid_tier_defaults_to_C():
    client = _mock_anthropic(
        search_urls=["https://r.com"],
        signals_json=[{
            "signal_type": "complaint", "url": "https://r.com",
            "evidence_snippet": "x", "tier": "XYZ",
        }],
    )
    recs = await find_demand_signals({"title": "X"}, client=client, model="m")
    assert recs[0].tier == "C"


@pytest.mark.asyncio
async def test_citation_offset():
    client = _mock_anthropic(
        search_urls=["https://a.com"],
        signals_json=[{"signal_type": "rfp", "url": "https://a.com",
                       "evidence_snippet": "x", "tier": "S"}],
    )
    recs = await find_demand_signals(
        {"title": "X"}, client=client, model="m", citation_offset=20,
    )
    assert recs[0].citation_id == "D21"


def _rec(tier: str, signal_type: str = "complaint") -> DemandSignalRecord:
    return DemandSignalRecord(
        citation_id="D1", signal_type=signal_type, url="https://x.com",
        snippet="", tier=tier, source_query="q", domain="x.com",
    )


def test_aggregate_S_requires_S_plus_A_or_S():
    assert aggregate_demand_tier([_rec("S"), _rec("A")]) == "S"
    assert aggregate_demand_tier([_rec("S")]) == "B"  # alone, S is just one A-or-better
    assert aggregate_demand_tier([_rec("S"), _rec("S")]) == "S"


def test_aggregate_returns_D_when_empty():
    assert aggregate_demand_tier([]) == "D"


def test_aggregate_B_with_two_complaints():
    assert aggregate_demand_tier([_rec("B"), _rec("B")]) == "B"
