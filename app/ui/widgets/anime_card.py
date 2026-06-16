from __future__ import annotations

from PyQt6.QtCore import QEvent, QObject, Qt, pyqtSignal
from PyQt6.QtGui import QContextMenuEvent, QMouseEvent
from qfluentwidgets import ToolButton

from ...config.app_config import AppConfig
from ...models.anime import Anime
from ..actions import set_favorite
from .base_card import BaseCard


class _HeartMenuForwarder(QObject):
    def __init__(self, card: "AnimeCard", parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._card = card

    def eventFilter(self, a0: QObject | None, a1: QEvent | None) -> bool:
        if a1 is not None and a1.type() == QEvent.Type.MouseButtonPress:
            mouse_event = a1
            if mouse_event.button() == Qt.MouseButton.RightButton:
                pos = a0.mapTo(self._card, mouse_event.position().toPoint())
                wrapped = QContextMenuEvent(
                    QContextMenuEvent.Reason.Mouse,
                    pos,
                    mouse_event.globalPosition().toPoint(),
                )
                self._card.contextMenuEvent(wrapped)
                return True
        return False


class AnimeCard(BaseCard):
    favoriteToggled = pyqtSignal(object, bool)

    def __init__(self, anime: Anime, parent=None) -> None:
        if not isinstance(anime, Anime):
            raise TypeError(f"Expected Anime, got {type(anime).__name__}")

        theme = AppConfig.theme()
        base_h = theme.get("ui", "cards", "base", "size", "height", default=283)

        super().__init__(anime, content_h=base_h, parent=parent)

        heart_size = theme.get("ui", "cards", "anime", "heart_size", default=32)
        heart_x_right = theme.get(
            "ui", "cards", "anime", "heart_offset", "x_right", default=38
        )
        heart_y = theme.get("ui", "cards", "anime", "heart_offset", "y", default=6)

        self.heart_btn = ToolButton(self.cover_label)
        self.heart_btn.setProperty("role", "favoriteBadge")
        self.heart_btn.setFixedSize(heart_size, heart_size)
        self.heart_btn.move(self._w - heart_x_right, heart_y)
        self.heart_btn.setIcon(AppConfig.themed_icon("Heart.svg"))
        self.heart_btn.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu)
        self.heart_btn.clicked.connect(self._on_heart_clicked)
        self.heart_btn.installEventFilter(_HeartMenuForwarder(self, self.heart_btn))
        self.heart_btn.raise_()

    def set_favorite(self, value: bool) -> None:
        self.anime.favorite = value
        self.heart_btn.setIcon(AppConfig.themed_icon("Heart.svg"))

    def _on_heart_clicked(self) -> None:
        new_value = not self.anime.favorite
        self.anime.favorite = new_value
        self.heart_btn.setIcon(AppConfig.themed_icon("Heart.svg"))
        self.favoriteToggled.emit(self.anime, new_value)
        if set_favorite(self.anime, new_value):
            self.update_status_badge()

    def mousePressEvent(self, e: QMouseEvent) -> None:
        if self.heart_btn.underMouse():
            super().mousePressEvent(e)
            return
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e: QMouseEvent) -> None:
        if self.heart_btn.underMouse():
            return
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.anime)
