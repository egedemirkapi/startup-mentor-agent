import json
from unittest.mock import MagicMock

import pytest

from mentor.saturation.classify import (
    CompetitorRecord,
    classify_saturation,
    funded_competitor_gate,
)
from mentor.saturation.search import find_competitors


def _mock_anthropic(*, search_urls: list[str], competitors_json: list[dict]) -> MagicMock:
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
    text_block.text = json.dumps({"competitors": competitors_json})

    resp.content = [search_block, text_block]
    client.messages.create.return_value = resp
    return client


@pytest.mark.asyncio
async def test_strips_hallucinated_urls():
    """Any competitor URL not in the real search result set must be dropped."""
    client = _mock_anthropic(
        search_urls=["https://real.com"],
        competitors_json=[
            {"name": "Real", "url": "https://real.com",
             "what_they_do": "real product", "funding_stage": "Series B"},
            {"name": "Fake", "url": "https://fake.invalid",  # not in search results
             "what_they_do": "invented", "funding_stage": "Series F"},
        ],
    )
    comps = await find_competitors({"title": "X"}, client=client, model="m")
    assert len(comps) == 1
    assert comps[0].url == "https://real.com"


@pytest.mark.asyncio
async def test_dedupes_by_domain():
    client = _mock_anthropic(
        search_urls=["https://acme.com", "https://acme.com/pricing", "https://beta.io"],
        competitors_json=[
            {"name": "Acme", "url": "https://acme.com", "what_they_do": "A"},
            {"name": "Acme pricing page", "url": "https://acme.com/pricing", "what_they_do": "A"},
            {"name": "Beta", "url": "https://beta.io", "what_they_do": "B"},
        ],
    )
    comps = await find_competitors({"title": "X"}, client=client, model="m")
    domains = {c.domain for c in comps}
    assert domains == {"acme.com", "beta.io"}


@pytest.mark.asyncio
async def test_denylist_filters_aggregators():
    client = _mock_anthropic(
        search_urls=[
            "https://techcrunch.com/article",
            "https://linkedin.com/x",
            "https://realco.com",
        ],
        competitors_json=[
            {"name": "TC article", "url": "https://techcrunch.com/article",
             "what_they_do": "news"},
            {"name": "LI", "url": "https://linkedin.com/x", "what_they_do": "social"},
            {"name": "RealCo", "url": "https://realco.com", "what_they_do": "product"},
        ],
    )
    comps = await find_competitors({"title": "X"}, client=client, model="m")
    assert [c.domain for c in comps] == ["realco.com"]


@pytest.mark.asyncio
async def test_funding_amount_never_inflated_when_null():
    client = _mock_anthropic(
        search_urls=["https://a.com"],
        competitors_json=[{
            "name": "A", "url": "https://a.com", "what_they_do": "x",
            "funding_stage": None, "funding_amount": None,
        }],
    )
    comps = await find_competitors({"title": "X"}, client=client, model="m")
    assert comps[0].funding_stage is None
    assert comps[0].funding_amount is None


@pytest.mark.asyncio
async def test_citation_offset():
    client = _mock_anthropic(
        search_urls=["https://a.com", "https://b.com"],
        competitors_json=[
            {"name": "A", "url": "https://a.com", "what_they_do": "x"},
            {"name": "B", "url": "https://b.com", "what_they_do": "x"},
        ],
    )
    comps = await find_competitors(
        {"title": "X"}, client=client, model="m", citation_offset=10,
    )
    assert [c.citation_id for c in comps] == ["C11", "C12"]


def test_classify_tiers():
    def _c(n: int) -> list[CompetitorRecord]:
        return [
            CompetitorRecord(
                citation_id=f"C{i}", name=f"c{i}", url=f"https://co{i}.com",
                snippet="", funding_stage=None, funding_amount=None,
                source_query="q", domain=f"co{i}.com",
            )
            for i in range(n)
        ]

    assert classify_saturation(_c(6))[0] == "SATURATED"
    assert classify_saturation(_c(3))[0] == "CROWDED"
    assert classify_saturation(_c(1))[0] == "GREEN"
    assert classify_saturation(_c(0))[0] == "TOO_EARLY"


def test_funded_gate():
    comps = [
        CompetitorRecord(
            citation_id="C1", name="A", url="https://a.com", snippet="",
            funding_stage="Series A", funding_amount="$10M",
            source_query="q", domain="a.com",
        ),
        CompetitorRecord(
            citation_id="C2", name="B", url="https://b.com", snippet="",
            funding_stage="Series B", funding_amount=None,
            source_query="q", domain="b.com",
        ),
    ]
    _, funded = classify_saturation(comps)
    assert funded == 2
    killed, reason = funded_competitor_gate(funded)
    assert killed is True
    assert "WE CAN'T CONTINUE" in reason


def test_funded_gate_below_threshold():
    comps = [
        CompetitorRecord(
            citation_id="C1", name="A", url="https://a.com", snippet="",
            funding_stage="Series A", funding_amount=None,
            source_query="q", domain="a.com",
        ),
    ]
    _, funded = classify_saturation(comps)
    killed, _ = funded_competitor_gate(funded)
    assert killed is False
