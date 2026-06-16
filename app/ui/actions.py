from __future__ import annotations

from typing import Literal

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor
from qfluentwidgets import BodyLabel, isDarkTheme

from ..config.app_config import AppConfig
from ..models.anime import Anime, AnimeStatus
from ..models.library import get_library
from ..theme.catppuccin import palette_for
from .signal_bus import signalBus

BadgeRole = Literal["type", "episodes", "year", "score", "status", "genre"]


def _resolve_badge_color(role: str, theme) -> QColor:
    badges = theme.get("ui", "cards", "hover_tip", "badges", default={}) or {}
    spec = badges.get(role) if isinstance(badges, dict) else None
    flavor = "dark" if isDarkTheme() else "light"
    if isinstance(spec, dict):
        hex_ = spec.get(flavor)
        if hex_:
            return QColor(hex_)
    palette = palette_for(flavor)
    return QColor(palette.get("overlay1", "#7c7f93"))


def make_pill_badge(text: str, role: str, *, set_foreground: bool = True) -> BodyLabel:
    if not text:
        badge = BodyLabel("")
        badge.hide()
        return badge
    theme = AppConfig.theme()
    badge = BodyLabel(text)
    badge.setProperty("role", f"hoverTipBadge{role.capitalize()}")
    badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
    bg = _resolve_badge_color(role, theme)
    fg = QColor("#eff1f5")
    if set_foreground:
        if bg.lightness() > 160:
            fg = QColor("#1e1e28")
    pad_cfg = theme.get(
        "ui",
        "cards",
        "hover_tip",
        "tag_padding",
        default={"l": 8, "t": 3, "r": 8, "b": 3},
    )
    radius = theme.get("ui", "cards", "hover_tip", "tag_radius", default=6)
    fs = theme.get("ui", "cards", "hover_tip", "badge_font_size", default=11)
    fw = theme.get("ui", "cards", "hover_tip", "badge_font_weight", default="600")
    qss = (
        f"background-color: {bg.name()}; "
        + (f"color: {fg.name()}; " if set_foreground else "")
        + f"border-radius: {radius}px;"
        f" padding: {pad_cfg.get('t', 3)}px {pad_cfg.get('r', 8)}px "
        f"{pad_cfg.get('b', 3)}px {pad_cfg.get('l', 8)}px;"
        f" font-size: {fs}px; font-weight: {fw};"
    )
    badge.setStyleSheet(qss)
    return badge


_STATUS_LABEL_OVERRIDES: dict[str, str] = {
    "currently airing": "Airing",
    "finished airing": "Finished",
    "not yet aired": "Upcoming",
}


def short_airing_label(status: str | None) -> str:
    if not status:
        return ""
    normalized = status.strip()
    if not normalized or normalized.lower() == "unknown":
        return ""
    return _STATUS_LABEL_OVERRIDES.get(normalized.lower(), normalized)


def pill_badges_for_anime(anime: Anime) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    if anime.anime_type:
        out.append(("type", anime.anime_type))
    if anime.episodes is not None:
        suffix = "eps" if anime.episodes > 1 else "ep"
        out.append(("episodes", f"{anime.episodes} {suffix}"))
    if anime.year is not None:
        out.append(("year", str(anime.year)))
    label = short_airing_label(anime.status)
    if label:
        out.append(("status", label))
    return out


def make_anime_badges(anime: Anime, *, include_score: bool = False) -> list[BodyLabel]:
    rows = pill_badges_for_anime(anime)
    badges = [make_pill_badge(text, role) for role, text in rows]
    if include_score and anime.score is not None:
        badges.append(make_pill_badge(f"\u2605 {anime.score:.1f}", "score"))
    return badges


def set_status(anime: Anime, status: AnimeStatus) -> None:
    lib = get_library()
    existing = lib.get(anime.mal_id)
    lib.add(anime, status)
    anime.tracking_status = status.value
    if existing is not None:
        signalBus.libraryStatusChanged.emit(anime, status.value)
    else:
        signalBus.libraryAdded.emit(anime)
    signalBus.libraryChanged.emit()


def remove_from_library(anime: Anime) -> bool:
    lib = get_library()
    if lib.get(anime.mal_id) is None:
        return False
    lib.remove(anime.mal_id)
    signalBus.libraryRemoved.emit(anime)
    signalBus.libraryChanged.emit()
    return True


def set_favorite(anime: Anime, value: bool) -> bool:
    lib = get_library()
    existing = lib.get(anime.mal_id)
    if existing is None:
        lib.add(anime, AnimeStatus.PLAN)
    lib.set_favorite(anime.mal_id, value)
    anime.favorite = value
    signalBus.libraryFavoriteToggled.emit(anime, value)
    signalBus.libraryChanged.emit()
    return True


def toggle_favorite(anime: Anime) -> bool:
    lib = get_library()
    existing = lib.get(anime.mal_id)
    new_val = not bool(
        getattr(existing, "favorite", False) if existing else anime.favorite
    )
    return set_favorite(anime, new_val) or bool(anime.favorite)


def is_favorite(anime: Anime) -> bool:
    entry = get_library().get(anime.mal_id)
    return bool(getattr(entry, "favorite", False) or anime.favorite)


def current_status(anime: Anime) -> AnimeStatus | None:
    entry = get_library().get(anime.mal_id)
    if entry is None:
        return None
    try:
        return AnimeStatus(entry.tracking_status)
    except ValueError:
        return None
