"""Cluster Intel items into themes by entity overlap + classification.

Deliberately simple: no embeddings, no LLM. We want fast, deterministic,
explainable clusters. Each theme is anchored on (top company entity, classification).
Items that don't share a company entity fall into a per-classification bucket.
"""
import json
from collections import defaultdict
from dataclasses import dataclass, field
from typing import Iterable

from mentor.ingest.reader import IntelItem


@dataclass
class Theme:
    name: str
    classification: str
    entities: list[str] = field(default_factory=list)
    item_ids: list[int] = field(default_factory=list)
    sample_titles: list[str] = field(default_factory=list)

    @property
    def item_count(self) -> int:
        return len(self.item_ids)


def _first_company(item: IntelItem) -> str | None:
    companies = item.entities.get("companies") or []
    if not companies:
        return None
    return companies[0].strip().lower() if isinstance(companies[0], str) else None


def cluster_items(items: Iterable[IntelItem], min_cluster_size: int = 2) -> list[Theme]:
    """Group items into themes.

    A theme is keyed by (top company entity, classification). Singleton themes
    (1 item) fall through to a per-classification catchall so we don't lose
    them — they often surface emerging trends with no anchor company yet.
    """
    by_key: dict[tuple[str, str], Theme] = {}
    no_company: dict[str, list[IntelItem]] = defaultdict(list)

    for it in items:
        if not it.classification:
            continue
        company = _first_company(it)
        if company is None:
            no_company[it.classification].append(it)
            continue
        key = (company, it.classification)
        theme = by_key.get(key)
        if theme is None:
            theme = Theme(
                name=f"{company} / {it.classification}",
                classification=it.classification,
                entities=[company],
            )
            by_key[key] = theme
        theme.item_ids.append(it.id)
        if len(theme.sample_titles) < 5:
            theme.sample_titles.append(it.title)

    themes = [t for t in by_key.values() if t.item_count >= min_cluster_size]

    for classification, group in no_company.items():
        if not group:
            continue
        theme = Theme(
            name=f"emerging / {classification}",
            classification=classification,
            entities=[],
        )
        for it in group[:20]:
            theme.item_ids.append(it.id)
            if len(theme.sample_titles) < 5:
                theme.sample_titles.append(it.title)
        if theme.item_count >= min_cluster_size:
            themes.append(theme)

    themes.sort(key=lambda t: t.item_count, reverse=True)
    return themes


def theme_to_row(theme: Theme) -> dict:
    """Project a Theme into kwargs for the Signal SQLModel."""
    return {
        "theme": theme.name,
        "entities_json": json.dumps(theme.entities),
        "item_count": theme.item_count,
        "item_ids_json": json.dumps(theme.item_ids),
        "sample_titles_json": json.dumps(theme.sample_titles),
    }
