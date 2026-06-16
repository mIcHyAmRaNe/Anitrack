from __future__ import annotations

from typing import Any

from loguru import logger

from ..models.anime import validate_mal_id
from .api_client import client


def fetch_detail(mal_id: int) -> tuple[dict[str, Any], list, list, list]:
    validate_mal_id(mal_id)

    fetchers = [
        ("full", lambda: client().get_anime_full(mal_id)),
        ("characters", lambda: client().get_anime_characters(mal_id)),
        ("relations", lambda: client().get_anime_relations(mal_id)),
        ("recommendations", lambda: client().get_recommendations(mal_id)),
    ]

    results = {}
    for label, op in fetchers:
        try:
            data = op()
            results[label] = data.get("data") if label == "full" else data
            logger.info("Fetched {} for mal_id={}", label, mal_id)
        except Exception as exc:
            logger.error("Failed to fetch {} [{}]: {}", label, mal_id, exc)

    return (
        results.get("full", {}),
        results.get("characters", []),
        results.get("relations", []),
        results.get("recommendations", []),
    )
