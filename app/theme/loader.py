from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_THEME_FILENAME = "theme.json"


def find_theme_json() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = Path(sys._MEIPASS) / "app" / "theme" / _THEME_FILENAME
        if bundled.exists():
            return bundled
    return Path(__file__).resolve().parent / _THEME_FILENAME


class ThemeConfig:
    def __init__(self, data: dict[str, Any], source: Path) -> None:
        self._data = data
        self._source = source

    @property
    def source(self) -> Path:
        return self._source

    def get(self, *keys: str, default: Any = None) -> Any:
        node: Any = self._data
        for key in keys:
            if not isinstance(node, dict) or key not in node:
                return default
            node = node[key]
        return node

    def as_dict(self) -> dict[str, Any]:
        return self._data


_DEFAULT_CACHE: ThemeConfig | None = None


def load_theme(reload: bool = False) -> ThemeConfig:
    global _DEFAULT_CACHE
    if _DEFAULT_CACHE is None or reload:
        path = find_theme_json()
        _DEFAULT_CACHE = ThemeConfig(json.loads(path.read_text("utf-8")), path)
    return _DEFAULT_CACHE
