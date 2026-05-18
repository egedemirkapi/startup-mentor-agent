import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mentor.strategy.generate import REQUIRED_FIELDS, generate_strategy

_PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "strategy.txt"


@pytest.fixture(autouse=True)
def _cd_to_repo_root(monkeypatch):
    monkeypatch.chdir(_PROMPT.parents[1])


def _full_strategy() -> dict:
    return {
        "positioning": "For VP Compliance at US regional banks, X is the audit platform that... unlike Acme [C1].",
        "icp_detail": "VP Compliance + Director Internal Audit at $5-50B AUM US banks",
        "distribution_wedge": "Big-4 audit partnerships [D1]",
        "first_ten_customers": "10 named tier-2 banks",
        "pricing_hypothesis": "$60-120K/yr seat+platform anchored to AuditBoard [C2]",
        "six_month_milestones": "M1, M2, M3 with $ targets",
        "what_would_have_to_be_true": "1. ... 2. ... 3. ...",
        "key_risks": "1. ... 2. ...",
        "verdict": "GO",
    }


def _mock(payload: dict) -> MagicMock:
    client = MagicMock()
    fake = MagicMock()
    fake.content = [MagicMock(text=json.dumps(payload))]
    client.messages.create.return_value = fake
    return client


@pytest.mark.asyncio
async def test_generates_full_strategy():
    client = _mock(_full_strategy())
    out = await generate_strategy(
        idea={"title": "X", "icp": "VP Compliance"},
        competitors=[{"citation_id": "C1", "url": "https://acme.com"}],
        demand_signals=[{"citation_id": "D1", "url": "https://gov/rfp"}],
        demand_tier="A",
        client=client, model="m",
    )
    assert out is not None
    assert out["verdict"] == "GO"
    assert REQUIRED_FIELDS.issubset(out.keys())


@pytest.mark.asyncio
async def test_returns_none_on_missing_fields():
    incomplete = _full_strategy()
    del incomplete["positioning"]
    client = _mock(incomplete)
    out = await generate_strategy(
        {"title": "X"}, [], [], "C", client=client, model="m",
    )
    assert out is None


@pytest.mark.asyncio
async def test_invalid_verdict_falls_back_to_hold():
    payload = _full_strategy()
    payload["verdict"] = "MAYBE_LATER"
    client = _mock(payload)
    out = await generate_strategy(
        {"title": "X"}, [], [], "C", client=client, model="m",
    )
    assert out is not None
    assert out["verdict"] == "HOLD"


@pytest.mark.asyncio
async def test_returns_none_on_unparseable_output():
    client = MagicMock()
    fake = MagicMock()
    fake.content = [MagicMock(text="not json")]
    client.messages.create.return_value = fake
    out = await generate_strategy(
        {"title": "X"}, [], [], "C", client=client, model="m",
    )
    assert out is None
