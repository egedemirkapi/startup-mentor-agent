from datetime import datetime, timezone

from mentor.ingest.clusterer import cluster_items, theme_to_row
from mentor.ingest.reader import IntelItem


def _it(id_: int, title: str, classification: str, companies: list[str]) -> IntelItem:
    return IntelItem(
        id=id_, source="hn", url=f"https://x.com/{id_}", title=title, body=None,
        published_at=datetime.now(timezone.utc), classification=classification,
        entities={"companies": companies}, pre_score=5, ai_relevance=0.9,
    )


def test_cluster_groups_by_company_and_classification():
    items = [
        _it(1, "Anthropic ships Claude 5", "launch", ["Anthropic"]),
        _it(2, "Anthropic adds artifacts", "launch", ["Anthropic"]),
        _it(3, "Anthropic raises $3B", "funding", ["Anthropic"]),
        _it(4, "OpenAI launches Sora 3", "launch", ["OpenAI"]),
        _it(5, "OpenAI partners with Apple", "partnership", ["OpenAI"]),
    ]
    themes = cluster_items(items, min_cluster_size=2)
    names = [t.name for t in themes]
    assert "anthropic / launch" in names
    # singleton themes get dropped at min_cluster_size=2
    assert "anthropic / funding" not in names
    assert "openai / launch" not in names


def test_no_company_items_bucketed_by_classification():
    items = [
        _it(1, "Generic launch A", "launch", []),
        _it(2, "Generic launch B", "launch", []),
        _it(3, "Generic launch C", "launch", []),
    ]
    themes = cluster_items(items, min_cluster_size=2)
    assert any("emerging / launch" in t.name for t in themes)


def test_theme_to_row_is_serialisable():
    items = [
        _it(1, "T1", "launch", ["A"]),
        _it(2, "T2", "launch", ["A"]),
    ]
    theme = cluster_items(items, min_cluster_size=2)[0]
    row = theme_to_row(theme)
    assert row["item_count"] == 2
    assert "T1" in row["sample_titles_json"]


def test_skips_items_without_classification():
    items = [
        _it(1, "T1", "launch", ["A"]),
        _it(2, "T2", "launch", ["A"]),
        IntelItem(
            id=3, source="hn", url="https://x.com/3", title="T3", body=None,
            published_at=datetime.now(timezone.utc), classification=None,
            entities={}, pre_score=None, ai_relevance=None,
        ),
    ]
    themes = cluster_items(items, min_cluster_size=2)
    total_items = sum(t.item_count for t in themes)
    assert total_items == 2
