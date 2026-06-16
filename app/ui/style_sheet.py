from __future__ import annotations

import sys
from enum import Enum
from pathlib import Path

from qfluentwidgets import StyleSheetBase, Theme, qconfig


def _qss_dir() -> Path:
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        bundled = Path(sys._MEIPASS) / "app" / "resources" / "qss"
        if bundled.exists():
            return bundled
    return Path(__file__).resolve().parent.parent / "resources" / "qss"


class StyleSheet(StyleSheetBase, Enum):
    MAIN = "main"

    def path(self, theme: Theme = Theme.AUTO) -> str:
        theme = qconfig.theme if theme == Theme.AUTO else theme
        flavor = "dark" if theme == Theme.DARK else "light"
        return str(_qss_dir() / flavor / f"{self.value}.qss")
