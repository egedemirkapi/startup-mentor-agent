import json
from unittest.mock import MagicMock

import pytest

from mentor.research.claude_search import search_and_characterize


def _block(block_type: str, **fields) -> MagicMock:
    """Build a content block mock with the right `.type` and arbitrary fields."""
    b = MagicMock()
    b.type = block_type
    for k, v in fields.items():
        setattr(b, k, v)
    return b


def _search_result(url: str, title: str = "t") -> MagicMock:
    item = MagicMock()
    item.type = "web_search_result"
    item.url = url
    item.title = title
    return item


def _mock_response(*, search_urls: list[str], text_output: str) -> MagicMock:
    resp = MagicMock()
    search_block = _block(
        "web_search_tool_result",
        content=[_search_result(u) for u in search_urls],
    )
    text_block = _block("text", text=text_output)
    resp.content = [search_block, text_block]
    return resp


@pytest.mark.asyncio
async def test_returns_parsed_json_and_url_set():
    client = MagicMock()
    client.messages.create.return_value = _mock_response(
        search_urls=["https://a.com", "https://b.com"],
        text_output=json.dumps({"competitors": [{"name": "A", "url": "https://a.com"}]}),
    )
    parsed, urls = await search_and_characterize(
        "test instruction", "schema desc",
        client=client, model="m",
    )
    assert parsed == {"competitors": [{"name": "A", "url": "https://a.com"}]}
    assert urls == {"https://a.com", "https://b.com"}


@pytest.mark.asyncio
async def test_handles_markdown_fences():
    client = MagicMock()
    client.messages.create.return_value = _mock_response(
        search_urls=["https://a.com"],
        text_output='```json\n{"competitors": []}\n```',
    )
    parsed, urls = await search_and_characterize("i", "s", client=client, model="m")
    assert parsed == {"competitors": []}


@pytest.mark.asyncio
async def test_returns_empty_dict_on_unparseable():
    client = MagicMock()
    client.messages.create.return_value = _mock_response(
        search_urls=["https://a.com"],
        text_output="not json at all",
    )
    parsed, urls = await search_and_characterize("i", "s", client=client, model="m")
    assert parsed == {}
    # URLs still surface so caller knows search happened
    assert urls == {"https://a.com"}


@pytest.mark.asyncio
async def test_no_search_results_returns_empty_url_set():
    client = MagicMock()
    resp = MagicMock()
    resp.content = [_block("text", text='{"competitors": []}')]
    client.messages.create.return_value = resp
    parsed, urls = await search_and_characterize("i", "s", client=client, model="m")
    assert parsed == {"competitors": []}
    assert urls == set()
