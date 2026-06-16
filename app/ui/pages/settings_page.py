from __future__ import annotations

from loguru import logger
from PyQt6.QtCore import QSettings, QStandardPaths, Qt, QUrl
from PyQt6.QtGui import QDesktopServices, QKeySequence
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QKeySequenceEdit,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
from qfluentwidgets import (
    BodyLabel,
    ExpandGroupSettingCard,
    FolderListSettingCard,
    MessageBox,
    PushSettingCard,
    RangeSettingCard,
    ScrollArea,
    SettingCard,
    SettingCardGroup,
    TitleLabel,
)

from ...config.app_config import AppConfig
from ...config.settings import cfg
from ...models.library import get_library, library_path
from ..signal_bus import signalBus


class _ShortcutDialog(QDialog):
    def __init__(self, current: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Set Shortcut")
        self._edit = QKeySequenceEdit(QKeySequence(current), self)
        layout = QVBoxLayout(self)
        layout.addWidget(BodyLabel("Press the new shortcut:"))
        layout.addWidget(self._edit)
        btns = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        layout.addWidget(btns)

    def key_sequence(self) -> str:
        return self._edit.keySequence().toString()


class _LocalFoldersCard(FolderListSettingCard):
    _HINT = (
        "Add any folder where you keep local copies of anime episodes "
        "or fansubs. Once added, Anitrack will be able to jump straight "
        "to these locations when you open a file from the detail page, "
        "so you don't have to hunt through your filesystem by hand. "
        "Nothing in these folders is modified — they're only used as "
        "quick-access destinations."
    )

    def __init__(
        self, configItem, title: str, content: str, directory: str, parent=None
    ) -> None:
        super().__init__(configItem, title, content, directory, parent)
        self.hint_label = BodyLabel(self._HINT, self.view)
        self.hint_label.setWordWrap(True)
        self.hint_label.setProperty("role", "localFoldersHint")
        self.viewLayout.insertWidget(0, self.hint_label)


class SettingsPage(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("settingsInterface")
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        theme = AppConfig.theme()
        self._icon_size = theme.get("ui", "tool_button_icon_size", default=24)

        self.scrollArea = ScrollArea(self)
        self.scrollArea.setWidgetResizable(True)
        self.scrollArea.setHorizontalScrollBarPolicy(
            Qt.ScrollBarPolicy.ScrollBarAlwaysOff
        )
        self.scrollArea.enableTransparentBackground()
        self.scrollArea.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )

        self.host = QWidget(self.scrollArea)
        self.hostLayout = QVBoxLayout(self.host)
        self.hostLayout.setContentsMargins(
            theme.get("ui", "pages", "settings", "page_padding", "l", default=36),
            theme.get("ui", "pages", "settings", "page_padding", "t", default=28),
            theme.get("ui", "pages", "settings", "page_padding", "r", default=36),
            theme.get("ui", "pages", "settings", "page_padding", "b", default=28),
        )
        self.hostLayout.setSpacing(
            theme.get("ui", "pages", "settings", "page_spacing", default=12)
        )
        self.host.setLayout(self.hostLayout)
        self.scrollArea.setWidget(self.host)

        self.titleLabel = TitleLabel("Settings", self.host)
        self.hostLayout.addWidget(self.titleLabel)
        self.hostLayout.addSpacing(6)

        self.hostLayout.addSpacing(24)
        self._setup_shortcuts_section()

        self.hostLayout.addSpacing(24)
        self._setup_api_limits_section()

        self.hostLayout.addSpacing(24)
        self._setup_library_section()

        self.hostLayout.addStretch(1)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self.scrollArea)

    def _setup_shortcuts_section(self) -> None:
        self._shortcutsCard = ExpandGroupSettingCard(
            AppConfig.themed_icon("ArrowReset.svg"),
            "Shortcuts",
            "Configure keyboard shortcuts",
            parent=self.host,
        )
        # ExpandGroupSettingCard has HeaderSettingCard child with iconLabel
        for child in self._shortcutsCard.findChildren(object):
            if type(child).__name__ == "HeaderSettingCard" and hasattr(
                child, "iconLabel"
            ):
                child.iconLabel.setFixedSize(self._icon_size, self._icon_size)
                break
        self.hostLayout.addWidget(self._shortcutsCard)

        s = QSettings("Shortcuts")
        dflt_esc = QKeySequence(QKeySequence.StandardKey.Cancel).toString()
        dflt_find = QKeySequence(QKeySequence.StandardKey.Find).toString()

        self._escCard = PushSettingCard(
            "Change\u2026",
            AppConfig.themed_icon("ArrowReset.svg"),
            "Go Back",
            s.value("goBack", dflt_esc),
            self._shortcutsCard,
        )
        self._escCard.setIconSize(self._icon_size, self._icon_size)
        self._escCard.clicked.connect(
            lambda: self._change_shortcut("goBack", self._escCard, dflt_esc)
        )
        self._shortcutsCard.addGroupWidget(self._escCard)

        self._findCard = PushSettingCard(
            "Change\u2026",
            AppConfig.themed_icon("Search.svg"),
            "Focus Search",
            s.value("focusSearch", dflt_find),
            self._shortcutsCard,
        )
        self._findCard.setIconSize(self._icon_size, self._icon_size)
        self._findCard.clicked.connect(
            lambda: self._change_shortcut("focusSearch", self._findCard, dflt_find)
        )
        self._shortcutsCard.addGroupWidget(self._findCard)

    def _change_shortcut(self, key: str, card: SettingCard, default: str) -> None:
        s = QSettings("Shortcuts")
        current = s.value(key, default)
        dlg = _ShortcutDialog(current, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            seq = dlg.key_sequence()
            if seq:
                s.setValue(key, seq)
                card.setContent(seq)
                signalBus.shortcutsChanged.emit()

    def _setup_api_limits_section(self) -> None:
        self._limitsCard = ExpandGroupSettingCard(
            AppConfig.themed_icon("Search.svg"),
            "API Limits",
            "Control how much data is fetched from the API",
            parent=self.host,
        )
        # ExpandGroupSettingCard has HeaderSettingCard child with iconLabel
        for child in self._limitsCard.findChildren(object):
            if type(child).__name__ == "HeaderSettingCard" and hasattr(
                child, "iconLabel"
            ):
                child.iconLabel.setFixedSize(self._icon_size, self._icon_size)
                break
        self.hostLayout.addWidget(self._limitsCard)

        self._suggestionsCard = RangeSettingCard(
            cfg.suggestions_limit,
            AppConfig.themed_icon("Search.svg"),
            "Suggestions Limit",
            "Max search suggestions shown while typing",
            parent=self._limitsCard,
        )
        self._suggestionsCard.setIconSize(self._icon_size, self._icon_size)
        self._limitsCard.addGroupWidget(self._suggestionsCard)

        self._resultsCard = RangeSettingCard(
            cfg.result_limit,
            AppConfig.themed_icon("Globe.svg"),
            "Result Limit",
            "Max search results returned per query",
            parent=self._limitsCard,
        )
        self._resultsCard.setIconSize(self._icon_size, self._icon_size)
        self._limitsCard.addGroupWidget(self._resultsCard)

        self._charCard = RangeSettingCard(
            cfg.character_limit,
            AppConfig.themed_icon("Filter.svg"),
            "Character Limit",
            "Max character details fetched per anime",
            parent=self._limitsCard,
        )
        self._charCard.setIconSize(self._icon_size, self._icon_size)
        self._limitsCard.addGroupWidget(self._charCard)

    def _setup_library_section(self) -> None:
        group = SettingCardGroup("Library", self.host)
        # SettingCardGroup doesn't have iconLabel or setIconSize
        # It only shows text, no icon
        self.hostLayout.addWidget(group)

        self._foldersCard = _LocalFoldersCard(
            cfg.localAnimeFolders,
            "Local Anime Folders",
            "Quick-access destinations for downloaded anime episodes",
            directory=QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.MusicLocation
            ),
            parent=group,
        )
        self._foldersCard.folderChanged.connect(self._on_folders_changed)
        group.addSettingCard(self._foldersCard)
        self._foldersCard.card.iconLabel.setIcon(AppConfig.themed_icon("FolderAdd.svg"))
        self._foldersCard.card.setIconSize(self._icon_size, self._icon_size)

        lib_path = library_path()
        self._pathCard = PushSettingCard(
            "Open Folder",
            AppConfig.themed_icon("Folder.svg"),
            "Library File",
            str(lib_path),
            group,
        )
        self._pathCard.setIconSize(self._icon_size, self._icon_size)
        self._pathCard.clicked.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(lib_path.parent)))
        )
        group.addSettingCard(self._pathCard)

        self._loadCard = PushSettingCard(
            "Load File\u2026",
            AppConfig.themed_icon("ArrowDownload.svg"),
            "Restore from File",
            "Load your library from a backup JSON file",
            group,
        )
        self._loadCard.setIconSize(self._icon_size, self._icon_size)
        self._loadCard.clicked.connect(self._on_load_library)
        group.addSettingCard(self._loadCard)

    def _on_folders_changed(self, folders: list[str]) -> None:
        logger.info("Local anime folders changed: {}", folders)

    def _on_load_library(self) -> None:
        path, _ = QFileDialog.getOpenFileName(
            self, "Load Library", "", "JSON Files (*.json)"
        )
        if not path:
            return
        msgBox = MessageBox(
            "Replace Library?",
            "This will replace your entire library with the contents of the selected file.\n\n"
            "This cannot be undone. Continue?",
            self,
        )
        msgBox.yesSignal.connect(lambda: self._do_load_library(path))
        msgBox.exec()

    def _do_load_library(self, path: str) -> None:
        try:
            lib = get_library()
            count = lib.load_from(path)
            signalBus.libraryChanged.emit()
            logger.info("Library restored from {} ({} entries)", path, count)
            self._pathCard.setContent(str(library_path()))
        except Exception as e:
            logger.error("Failed to load library from {}: {}", path, e)
