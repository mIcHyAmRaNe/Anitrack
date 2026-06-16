from __future__ import annotations

from pathlib import Path

from loguru import logger
from PyQt6.QtCore import (
    QEasingCurve,
    QEvent,
    QPropertyAnimation,
    Qt,
    QTimer,
    QUrl,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QColor,
    QContextMenuEvent,
    QDesktopServices,
    QEnterEvent,
    QPainter,
    QPaintEvent,
    QPixmap,
)
from PyQt6.QtWidgets import (
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    Action,
    BodyLabel,
    ElevatedCardWidget,
    FlyoutViewBase,
    ImageLabel,
    RoundMenu,
    StrongBodyLabel,
    TeachingTip,
    TeachingTipTailPosition,
    isDarkTheme,
    qconfig,
    renderQss,
)

from ...config.app_config import AppConfig
from ...models.anime import (
    STATUS_ICONS,
    Anime,
    AnimeStatus,
)
from ...models.library import get_library
from ...services.image_cache import (
    image_loader,
    placeholder_pixmap,
    rounded_pixmap,
)
from ...theme.catppuccin import flavor_for
from ..actions import (
    current_status,
    is_favorite,
    make_pill_badge,
    pill_badges_for_anime,
    remove_from_library,
    set_status,
    toggle_favorite,
)


_HOVER_TIP_BEGIN = "{HOVER_TIP_BEGIN}"
_HOVER_TIP_END = "{HOVER_TIP_END}"
_HOVER_TIP_OBJECT_NAME = "BaseCardHoverTipView"


def _load_hover_tip_qss() -> str:
    import sys

    base = Path(__file__).resolve().parents[3] / "app" / "resources" / "qss"
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = Path(sys._MEIPASS) / "app" / "resources" / "qss"  # type: ignore[attr-defined]
        if bundled.exists():
            base = bundled
    flavor = "dark" if isDarkTheme() else "light"
    path = base / flavor / "main.qss"
    raw = path.read_text(encoding="utf-8")
    start_token = "\n" + _HOVER_TIP_BEGIN + "\n"
    end_token = "\n" + _HOVER_TIP_END
    start = raw.find(start_token)
    end = raw.find(end_token, start + len(start_token)) if start != -1 else -1
    if start == -1 or end == -1 or end <= start:
        return ""
    fragment = raw[start + len(start_token) : end].strip()
    return renderQss(fragment)


class _HoverTipView(FlyoutViewBase):
    def __init__(self, anime: Anime) -> None:
        super().__init__()
        self.setObjectName(_HOVER_TIP_OBJECT_NAME)

        tip_cfg = AppConfig.theme().get("ui", "cards", "hover_tip", default={}) or {}
        width = tip_cfg.get("width", 280)
        margins = tip_cfg.get("margins", {"l": 14, "t": 12, "r": 14, "b": 12})
        pad_xs = tip_cfg.get("spacing_xs", 4)
        pad_sm = tip_cfg.get("spacing_sm", 8)
        pad_md = tip_cfg.get("spacing_md", 10)

        self.setFixedWidth(width)
        flavor = flavor_for("dark" if isDarkTheme() else "light")
        self._surface = flavor.surface_elevated
        self._border = flavor.border

        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            margins.get("l", 14),
            margins.get("t", 12),
            margins.get("r", 14),
            margins.get("b", 12),
        )
        layout.setSpacing(pad_md)

        badge_row_items = pill_badges_for_anime(anime)
        if badge_row_items:
            info_row = QHBoxLayout()
            info_row.setContentsMargins(0, 0, 0, 0)
            info_row.setSpacing(pad_xs)
            for role, text in badge_row_items:
                info_row.addWidget(make_pill_badge(text, role))
            if anime.score is not None:
                info_row.addStretch(1)
                info_row.addWidget(
                    make_pill_badge(f"\u2605 {anime.score:.1f}", "score")
                )
            layout.addLayout(info_row)

        if anime.genres:
            genre_row = QHBoxLayout()
            genre_row.setSpacing(pad_xs)
            genre_row.setContentsMargins(0, 0, 0, 0)
            for g in anime.genres:
                tag = make_pill_badge(g, "genre")
                tag.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Fixed)
                genre_row.addWidget(tag)
            genre_row.addStretch(1)
            layout.addLayout(genre_row)
            layout.setSpacing(pad_sm)

        max_chars = tip_cfg.get("max_chars", 220)
        synopsis = anime.synopsis or "No synopsis available."
        if len(synopsis) > max_chars:
            synopsis = synopsis[:max_chars].rstrip() + "..."
        synopsis_lbl = BodyLabel(synopsis)
        synopsis_lbl.setWordWrap(True)
        synopsis_lbl.setProperty("role", "hoverTipSynopsis")
        synopsis_lbl.setFixedWidth(width)
        layout.addWidget(synopsis_lbl)

        self.setStyleSheet(_load_hover_tip_qss())

    def paintEvent(self, e: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setBrush(QColor(self._surface))
        painter.setPen(QColor(self._border))
        painter.drawRoundedRect(self.rect().adjusted(1, 1, -1, -1), 8, 8)


class BaseCard(ElevatedCardWidget):
    clicked = pyqtSignal(object)

    def __init__(
        self,
        anime: Anime,
        content_h: int,
        card_w: int | None = None,
        parent: QWidget | None = None,
    ) -> None:
        if not isinstance(anime, Anime):
            raise TypeError(f"Expected Anime, got {type(anime).__name__}")
        if content_h <= 0:
            raise ValueError(f"content_h must be positive, got {content_h}")

        super().__init__(parent)
        self.anime = anime

        theme = AppConfig.theme()
        self._w = (
            card_w
            if card_w is not None
            else theme.get("ui", "cards", "base", "size", "width", default=210)
        )
        self._h = content_h

        self.setFixedSize(self._w, self._h)
        self.setBorderRadius(theme.get("ui", "cards", "base", "radius", default=10))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMouseTracking(True)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

        self.cover_label = ImageLabel(self)
        self.cover_label.setFixedSize(self._w, self._h)
        self.cover_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover_label.setMouseTracking(True)
        self.cover_label.setAttribute(Qt.WidgetAttribute.WA_Hover, True)
        self.cover_label.setPixmap(
            rounded_pixmap(
                placeholder_pixmap(self._w, self._h),
                theme.get("ui", "cards", "base", "radius", default=10),
            )
        )

        ov = theme.get("ui", "cards", "base", "bottom_overlay", default={})
        overlay_h = ov.get("height", 70)
        radius = theme.get("ui", "cards", "base", "radius", default=10)
        self.bottom_overlay = QWidget(self.cover_label)
        self.bottom_overlay.setProperty("role", "bottomOverlay")
        self.bottom_overlay.setFixedSize(self._w, overlay_h)
        self.bottom_overlay.move(0, self._h - overlay_h)
        self.bottom_overlay.setAttribute(
            Qt.WidgetAttribute.WA_TransparentForMouseEvents
        )
        self._apply_overlay_qss(ov, radius)

        self.title = StrongBodyLabel(self.bottom_overlay)
        self.title.setProperty("role", "cardTitle")
        self.title.setText("")
        self.title.setAlignment(
            Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignVCenter
        )
        self.title.setWordWrap(True)
        title_h = theme.get("ui", "cards", "base", "title_height", default=34)
        self.title.setGeometry(0, overlay_h - title_h, self._w, title_h)
        self._apply_title_qss()

        self.status_badge = ImageLabel(self.cover_label)
        self.status_badge.setProperty("role", "statusBadge")
        status_badge_size = theme.get(
            "ui", "cards", "base", "status_badge_size", default=32
        )
        self.status_badge.setFixedSize(status_badge_size, status_badge_size)
        self.status_badge.move(
            theme.get("ui", "cards", "base", "status_badge_offset", "x", default=8),
            theme.get("ui", "cards", "base", "status_badge_offset", "y", default=8),
        )
        self.status_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)

        dim_cfg = theme.get("ui", "cards", "base", "dim_layer", default={}) or {}
        self._dim_alpha_idle = float(dim_cfg.get("alpha_idle", 0.2))
        self._dim_alpha_hover = float(dim_cfg.get("alpha_hover", 0.0))
        self._dim_duration = int(dim_cfg.get("duration_ms", 160))
        self.dim_overlay = QWidget(self.cover_label)
        self.dim_overlay.setObjectName("dimOverlay")
        self.dim_overlay.setProperty("role", "dimOverlay")
        self.dim_overlay.setProperty("dimState", "idle")
        self.dim_overlay.setFixedSize(self._w, self._h)
        self.dim_overlay.move(0, 0)
        self.dim_overlay.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.dim_overlay.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground)
        opacity_effect = QGraphicsOpacityEffect(self.dim_overlay)
        opacity_effect.setOpacity(self._dim_alpha_idle)
        self.dim_overlay.setGraphicsEffect(opacity_effect)
        self._dim_anim = QPropertyAnimation(opacity_effect, b"opacity", self)
        self._dim_anim.setDuration(self._dim_duration)
        self._dim_anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self.dim_overlay.show()

        self._tip: TeachingTip | None = None
        self._tip_timer = QTimer(self)
        self._tip_timer.setSingleShot(True)
        self._tip_timer.timeout.connect(self._show_tip)
        qconfig.themeChanged.connect(self._on_theme_changed)

        self._setup_texts()
        self._load_image()
        self.dim_overlay.raise_()
        self.status_badge.raise_()
        self.update_status_badge()

    def _show_tip(self) -> None:
        if self._tip is not None or not self.isVisible():
            return
        try:
            self._tip = TeachingTip.make(
                view=_HoverTipView(self.anime),
                target=self.cover_label,
                duration=-1,
                tailPosition=TeachingTipTailPosition.LEFT,
                parent=self.window() or self,
            )
            self._tip.destroyed.connect(self._on_tip_destroyed)
        except Exception as e:
            logger.warning("Failed to show hover tip: {}", e)
            self._tip = None

    def _close_tip(self) -> None:
        self._tip_timer.stop()
        tip = self._tip
        if tip is None:
            return
        self._tip = None
        try:
            tip.close()
        except RuntimeError:
            pass

    def _on_tip_destroyed(self, _obj=None) -> None:
        self._tip = None

    def _on_theme_changed(self) -> None:
        self._close_tip()

    def enterEvent(self, e: QEnterEvent) -> None:  # noqa: N802
        super().enterEvent(e)
        self._set_dim_state(hover=True)
        delay = AppConfig.theme().get(
            "ui", "cards", "hover_tip", "show_delay_ms", default=150
        )
        self._tip_timer.start(max(0, int(delay)))

    def leaveEvent(self, e: QEvent) -> None:  # noqa: N802
        super().leaveEvent(e)
        self._set_dim_state(hover=False)
        self._close_tip()

    def hideEvent(self, a0) -> None:  # noqa: N802
        super().hideEvent(a0)
        self._close_tip()

    def _set_dim_state(self, *, hover: bool) -> None:
        if not hasattr(self, "_dim_anim"):
            return
        try:
            target = self._dim_alpha_hover if hover else self._dim_alpha_idle
            effect = self.dim_overlay.graphicsEffect()
            if isinstance(effect, QGraphicsOpacityEffect):
                self._dim_anim.stop()
                self._dim_anim.setStartValue(effect.opacity())
                self._dim_anim.setEndValue(target)
                self._dim_anim.start()
            self.dim_overlay.setProperty("dimState", "hover" if hover else "idle")
            style = self.dim_overlay.style()
            if style is not None:
                style.unpolish(self.dim_overlay)
                style.polish(self.dim_overlay)
        except RuntimeError:
            pass

    def update_status_badge(self) -> None:
        entry = get_library().get(self.anime.mal_id)
        if not entry:
            self.status_badge.hide()
            return
        try:
            status = AnimeStatus(entry.tracking_status)
        except ValueError:
            self.status_badge.hide()
            return
        icon_size = AppConfig.theme().get(
            "ui", "cards", "base", "status_badge_icon_size", default=26
        )
        self.status_badge.setPixmap(
            STATUS_ICONS[status.value].pixmap(icon_size, icon_size)
        )
        self.status_badge.setToolTip(f"Status: {status.label}")
        self.status_badge.show()

    def _setup_texts(self) -> None:
        title = self.anime.title or "Unknown"
        self.title.setText(title)
        self.title.setToolTip(title)

    def _apply_title_qss(self) -> None:
        self.title.setStyleSheet(
            "background: transparent;"
            "color: #ffffff;"
            "padding: 6px 8px;"
            "font-size: 12px;"
            "font-weight: 700;"
        )

    def _apply_overlay_qss(self, ov: dict, radius: int) -> None:
        s0 = ov.get("gradient_stop_0", 0)
        s4 = ov.get("gradient_stop_4", 90)
        s7 = ov.get("gradient_stop_7", 170)
        accent = flavor_for("dark" if isDarkTheme() else "light").accent
        overlay_qss = (
            "background: qlineargradient("
            "spread:pad, x1:0, y1:0, x2:0, y2:1,"
            f"stop:0 rgba(0, 0, 0, {s0}),"
            f"stop:0.4 rgba(0, 0, 0, {s4}),"
            f"stop:0.7 rgba(0, 0, 0, {s7}),"
            f"stop:1 {accent});"
            f"border-bottom-left-radius:{radius}px;"
            f"border-bottom-right-radius:{radius}px;"
        )
        self.bottom_overlay.setStyleSheet(overlay_qss)

    def _load_image(self) -> None:
        self._image_url = self.anime.image_url
        if self._image_url:
            image_loader().load(self._image_url, callback=self._on_image)

    def _on_image(self, url: str, pix: QPixmap) -> None:
        if url == self._image_url:
            scaled = pix.scaled(
                self._w,
                self._h,
                Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            if hasattr(self, "dim_overlay"):
                self.dim_overlay.raise_()
            self.status_badge.raise_()
            heart_btn = getattr(self, "heart_btn", None)
            if heart_btn is not None:
                heart_btn.raise_()
            self.cover_label.setPixmap(
                rounded_pixmap(
                    scaled,
                    AppConfig.theme().get("ui", "cards", "base", "radius", default=10),
                )
            )

    def deleteLater(self) -> None:  # noqa: N802
        self._close_tip()
        super().deleteLater()

    def contextMenuEvent(self, a0: QContextMenuEvent | None) -> None:  # noqa: N802
        if a0 is None:
            return
        self._show_context_menu(a0.globalPos())

    def _show_context_menu(self, global_pos) -> None:
        menu = RoundMenu(parent=self)
        menu.addAction(
            Action(
                AppConfig.themed_icon("Info.svg"),
                "Open",
                triggered=lambda: self.clicked.emit(self.anime),
            )
        )
        mal_url = self.anime.url or f"https://myanimelist.net/anime/{self.anime.mal_id}"
        menu.addAction(
            Action(
                AppConfig.themed_icon("Globe.svg"),
                "Open in browser",
                triggered=lambda: QDesktopServices.openUrl(QUrl(mal_url)),
            )
        )
        menu.addSeparator()

        tracked = get_library().get(self.anime.mal_id)
        cur = current_status(self.anime)

        status_menu = RoundMenu(
            (f"Move to \u2014 {cur.label}" if cur is not None else "Add to"),
            menu,
        )
        for s in AnimeStatus:
            act = Action(
                s.label,
                triggered=lambda checked, st=s: set_status(self.anime, st),
            )
            act.setCheckable(True)
            act.setChecked(cur == s)
            status_menu.addAction(act)
        status_menu.addSeparator()
        remove_act = Action(
            AppConfig.themed_icon("Delete.svg"),
            "Remove from library",
            triggered=self._on_remove_from_library,
        )
        remove_act.setEnabled(tracked is not None)
        status_menu.addAction(remove_act)
        menu.addMenu(status_menu)

        fav = is_favorite(self.anime)
        menu.addAction(
            Action(
                AppConfig.themed_icon("Heart.svg"),
                "Remove from favorites" if fav else "Add to favorites",
                triggered=lambda: self._on_toggle_favorite(),
            )
        )

        self._extend_context_menu(menu)
        menu.exec(global_pos)

    def _extend_context_menu(self, menu: RoundMenu) -> None:
        return

    def _on_remove_from_library(self) -> None:
        if remove_from_library(self.anime):
            self.update_status_badge()

    def _on_toggle_favorite(self) -> None:
        toggle_favorite(self.anime)
        self.update_status_badge()
