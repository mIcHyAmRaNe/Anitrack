from __future__ import annotations

import os
from pathlib import Path

from PyQt6.QtGui import QIcon

from qfluentwidgets import FluentIconBase
from qfluentwidgets.common import writeSvg, isDarkTheme
from qfluentwidgets.common.config import Theme
from qfluentwidgets.common.icon import SvgIconEngine

from ..theme import ThemeConfig
from ..theme import load_theme as _load_theme_config

_APP_NAME = "anitrack"


class _SvgIcon(FluentIconBase):
    _LIGHT_FILL = "#4c4f69"
    _DARK_FILL = "#c6d0f5"

    def __init__(self, path: str) -> None:
        super().__init__()
        self._icon_path = path

    def path(self, theme=Theme.AUTO) -> str:
        return self._icon_path

    def icon(self, theme=Theme.AUTO, color=None):
        if color:
            return super().icon(theme, color)
        path = self.path(theme)
        is_dark = isDarkTheme() if theme == Theme.AUTO else (theme == Theme.DARK)
        fill = self._DARK_FILL if is_dark else self._LIGHT_FILL
        return QIcon(SvgIconEngine(writeSvg(path, fill=fill)))

    def render(self, painter, rect, theme=Theme.AUTO, indexes=None, **attributes):
        is_dark = isDarkTheme() if theme == Theme.AUTO else (theme == Theme.DARK)
        fill = self._DARK_FILL if is_dark else self._LIGHT_FILL
        attributes.setdefault("fill", fill)
        super().render(painter, rect, theme, indexes, **attributes)


def _platform_base(env_var: str, *fallback: Path) -> Path:
    value = os.environ.get(env_var)
    if value:
        return Path(value)
    for option in fallback:
        return option
    return Path.home()


def _local_app_data_dir() -> Path:
    if os.name == "nt":
        return (
            _platform_base("LOCALAPPDATA", Path.home() / "AppData" / "Local")
            / _APP_NAME
        )
    return _platform_base("XDG_DATA_HOME", Path.home() / ".local" / "share") / _APP_NAME


def _cache_base_dir() -> Path:
    if os.name == "nt":
        return (
            _platform_base("LOCALAPPDATA", Path.home() / "AppData" / "Local")
            / _APP_NAME
            / "cache"
        )
    return _platform_base("XDG_CACHE_HOME", Path.home() / ".cache") / _APP_NAME


class AppConfig:
    @classmethod
    def app_name(cls) -> str:
        return "Anitrack"

    @classmethod
    def app_version(cls) -> str:
        return "0.1.0"

    @classmethod
    def font_family(cls) -> str:
        return "Segoe UI"

    @classmethod
    def font_size(cls) -> int:
        return 10

    @classmethod
    def search_results_limit(cls) -> int:
        return 32

    @classmethod
    def suggestions_limit(cls) -> int:
        return 16

    @classmethod
    def characters_limit(cls) -> int:
        return 17

    @classmethod
    def api_base_url(cls) -> str:
        return "https://api.jikan.moe/v4"

    @classmethod
    def api_timeout(cls) -> float:
        return 15.0

    @classmethod
    def api_max_retries(cls) -> int:
        return 3

    @classmethod
    def api_min_interval(cls) -> float:
        return 0.4

    @classmethod
    def data_dir(cls) -> Path:
        path = _local_app_data_dir()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @classmethod
    def cache_dir(cls) -> Path:
        path = _cache_base_dir()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @classmethod
    def api_cache_dir(cls) -> Path:
        path = cls.cache_dir() / "api_responses"
        path.mkdir(parents=True, exist_ok=True)
        return path

    @classmethod
    def logs_dir(cls) -> Path:
        path = cls.data_dir() / "logs"
        path.mkdir(parents=True, exist_ok=True)
        return path

    _ICONS_DIR: Path = Path(__file__).resolve().parent.parent / "resources" / "icons"

    @classmethod
    def icon_path(cls, name: str) -> str:
        return str(cls._ICONS_DIR / name)

    @classmethod
    def themed_icon(cls, name: str) -> QIcon:
        return _SvgIcon(cls.icon_path(name)).icon()

    @classmethod
    def theme(cls) -> ThemeConfig:
        return _load_theme_config()
