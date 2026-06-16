from __future__ import annotations

from qfluentwidgets import (
    ConfigItem,
    FolderListValidator,
    QConfig,
    RangeConfigItem,
    RangeValidator,
)


class Config(QConfig):
    localAnimeFolders = ConfigItem(
        "Library", "LocalAnimeFolders", [], FolderListValidator()
    )
    suggestions_limit = RangeConfigItem(
        "Search", "SuggestionsLimit", 16, RangeValidator(1, 32)
    )
    result_limit = RangeConfigItem("Search", "ResultLimit", 16, RangeValidator(1, 32))
    character_limit = RangeConfigItem(
        "Search", "CharacterLimit", 16, RangeValidator(1, 32)
    )


cfg = Config()
