import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mentor.deathtest.frontier import run_death_test, _b2b_sniff

_PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "deathtest.txt"


@pytest.fixture(autouse=True)
def _cd_to_repo_root(monkeypatch):
    monkeypatch.chdir(_PROMPT.parents[1])


def _mock_response(payload: dict) -> MagicMock:
    fake = MagicMock()
    fake.content = [MagicMock(text=json.dumps(payload))]
    return fake


@pytest.mark.asyncio
async def test_kills_when_frontier_lab_risk_high():
    """A Meteor-shaped idea (agent control layer for devs) must die at this gate."""
    idea = {
        "title": "Agent-native control layer for devs",
        "problem": "developers can't orchestrate AI agents",
        "icp": "VP Engineering at enterprise tech companies",
        "wedge": "F500 platform teams",
    }
    client = MagicMock()
    client.messages.create.return_value = _mock_response({
        "frontier_lab_risk": "HIGH",
        "frontier_lab_killed": True,
        "frontier_lab_reasoning": "Claude Code and Cursor already ship this.",
        "b2b_qualified": True,
        "b2b_reasoning": "ICP is enterprise.",
    })

    out = await run_death_test(idea, [], client=client, model="m")
    assert out["killed"] is True
    assert out["frontier_lab_killed"] is True
    assert "Claude Code" in out["kill_reason"]


@pytest.mark.asyncio
async def test_kills_consumer_idea_via_b2b_gate():
    idea = {
        "title": "AI dating coach app",
        "problem": "singles need help",
        "icp": "individuals on dating apps",
        "wedge": "consumer mobile app store",
    }
    client = MagicMock()
    # LLM might mistakenly say b2b_qualified=true, but deterministic sniff overrides.
    client.messages.create.return_value = _mock_response({
        "frontier_lab_risk": "MEDIUM",
        "frontier_lab_killed": False,
        "frontier_lab_reasoning": "Niche enough to survive frontier labs.",
        "b2b_qualified": True,
        "b2b_reasoning": "Sure, b2b.",
    })

    out = await run_death_test(idea, [], client=client, model="m")
    assert out["killed"] is True
    assert out["b2b_killed"] is True
    assert "consumer/SMB" in out["b2b_reasoning"]


@pytest.mark.asyncio
async def test_passes_when_both_gates_clear():
    idea = {
        "title": "SOX evidence collection for FIS-regulated banks",
        "problem": "quarterly SOX audits drown compliance teams",
        "icp": "VP Compliance at US regional banks $5-50B AUM",
        "wedge": "FIS-regulated banks; Workday integration",
    }
    client = MagicMock()
    client.messages.create.return_value = _mock_response({
        "frontier_lab_risk": "LOW",
        "frontier_lab_killed": False,
        "frontier_lab_reasoning": "Frontier labs won't touch SOX workflow specifics.",
        "b2b_qualified": True,
        "b2b_reasoning": "Enterprise compliance buyer with named budget line.",
    })

    out = await run_death_test(idea, [], client=client, model="m")
    assert out["killed"] is False
    assert out["kill_reason"] is None
    assert out["frontier_lab_risk"] == "LOW"


@pytest.mark.asyncio
async def test_fails_closed_on_unparseable_output():
    """If the death-test LLM returns garbage, we KILL — lenient bias is unacceptable."""
    idea = {"title": "X", "icp": "VP Compliance at enterprise banks"}
    client = MagicMock()
    fake = MagicMock()
    fake.content = [MagicMock(text="not json at all")]
    client.messages.create.return_value = fake

    out = await run_death_test(idea, [], client=client, model="m")
    assert out["killed"] is True
    assert "unparseable" in out["kill_reason"]


def test_b2b_sniff_consumer():
    assert _b2b_sniff({"icp": "indie hackers and creators"}) is False


def test_b2b_sniff_enterprise():
    assert _b2b_sniff({"icp": "VP Compliance at FIS-regulated banks"}) is True


def test_b2b_sniff_ambiguous():
    assert _b2b_sniff({"icp": "operations teams"}) is None
