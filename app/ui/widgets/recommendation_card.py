from __future__ import annotations

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QMouseEvent

from ...config.app_config import AppConfig
from ...models.anime import Anime, jpg_url_from_jikan
from ..signal_bus import signalBus
from .base_card import BaseCard


class RecommendationCard(BaseCard):
    def __init__(self, entry: dict, parent=None) -> None:
        if not isinstance(entry, dict):
            raise TypeError(f"Expected dict, got {type(entry).__name__}")
        anime = Anime(
            mal_id=entry.get("mal_id", 0),
            title=entry.get("title", ""),
            image_url=jpg_url_from_jikan(entry),
        )
        theme = AppConfig.theme()
        super().__init__(
            anime,
            content_h=theme.get(
                "ui", "cards", "recommendation", "size", "height", default=195
            ),
            card_w=theme.get(
                "ui", "cards", "recommendation", "size", "width", default=130
            ),
            parent=parent,
        )

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        if self.anime.mal_id and e.button() == Qt.MouseButton.LeftButton:
            signalBus.openAnimeDetail.emit(self.anime)
