import json
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from mentor.hypothesis.generate import generate_hypotheses
from mentor.ingest.clusterer import Theme

# Resolve prompts relative to the test file so pytest works from any CWD.
_PROMPT = Path(__file__).resolve().parents[1] / "prompts" / "hypothesis.txt"


@pytest.fixture(autouse=True)
def _cd_to_repo_root(monkeypatch):
    """generate_hypotheses reads prompts/hypothesis.txt as a relative path."""
    monkeypatch.chdir(_PROMPT.parents[1])


def _theme(name: str, classification: str = "launch") -> Theme:
    return Theme(
        name=name, classification=classification, entities=["acme"],
        item_ids=[1, 2], sample_titles=["t1", "t2"],
    )


@pytest.mark.asyncio
async def test_generate_parses_valid_json():
    themes = [_theme("acme / launch")]
    ideas_payload = {
        "ideas": [
            {
                "title": "SOX audit AI",
                "problem": "quarterly SOX audit evidence collection is painful",
                "icp": "VP Compliance at US regional banks",
                "current_solutions": "manual + Workday",
                "why_now": "long-context models can summarise evidence packs",
                "framework_lens": "Moore — beachhead segment",
                "wedge": "FIS-regulated banks $5-50B AUM",
            }
        ]
    }
    fake_resp = MagicMock()
    fake_resp.content = [MagicMock(text=json.dumps(ideas_payload))]
    client = MagicMock()
    client.messages.create.return_value = fake_resp

    out = await generate_hypotheses(themes, [], [], client=client, model="m")
    assert len(out) == 1
    assert out[0]["title"] == "SOX audit AI"


@pytest.mark.asyncio
async def test_generate_strips_markdown_fences():
    themes = [_theme("acme / launch")]
    inner = json.dumps({"ideas": [{
        "title": "X", "problem": "y", "icp": "z", "current_solutions": "a",
        "why_now": "b", "framework_lens": "c", "wedge": "d",
    }]})
    fake_resp = MagicMock()
    fake_resp.content = [MagicMock(text=f"```json\n{inner}\n```")]
    client = MagicMock()
    client.messages.create.return_value = fake_resp

    out = await generate_hypotheses(themes, [], [], client=client, model="m")
    assert len(out) == 1


@pytest.mark.asyncio
async def test_generate_drops_ideas_missing_required_fields():
    themes = [_theme("acme / launch")]
    fake_resp = MagicMock()
    fake_resp.content = [MagicMock(text=json.dumps({"ideas": [
        {"title": "complete", "problem": "p", "icp": "i", "current_solutions": "c",
         "why_now": "w", "framework_lens": "f", "wedge": "we"},
        {"title": "incomplete"},  # missing required fields → dropped
    ]}))]
    client = MagicMock()
    client.messages.create.return_value = fake_resp

    out = await generate_hypotheses(themes, [], [], client=client, model="m")
    assert len(out) == 1
    assert out[0]["title"] == "complete"


@pytest.mark.asyncio
async def test_generate_returns_empty_on_malformed_json():
    themes = [_theme("acme / launch")]
    fake_resp = MagicMock()
    fake_resp.content = [MagicMock(text="not json at all")]
    client = MagicMock()
    client.messages.create.return_value = fake_resp

    out = await generate_hypotheses(themes, [], [], client=client, model="m")
    assert out == []


@pytest.mark.asyncio
async def test_generate_no_themes_short_circuits():
    client = MagicMock()
    out = await generate_hypotheses([], [], [], client=client, model="m")
    assert out == []
    client.messages.create.assert_not_called()
