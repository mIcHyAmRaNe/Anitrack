from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

from loguru import logger
from PyQt6.QtCore import QRectF, QSettings, Qt
from PyQt6.QtGui import QAction, QIcon, QKeySequence
from PyQt6.QtWidgets import QApplication, QLineEdit, QWidget
from qfluentwidgets import (
    FluentWindow,
    InfoBar,
    InfoBarPosition,
    NavigationItemPosition,
)

from ..config.app_config import AppConfig
from ..models.anime import Anime, AnimeStatus
from ..services import api_client, image_cache
from .pages.about_page import AboutPage
from .pages.detail_page import DetailPage
from .pages.home_page import HomePage
from .pages.list_page import ListPage
from .pages.settings_page import SettingsPage
from .signal_bus import signalBus

_LIST_OBJECT_NAMES: dict[AnimeStatus, str] = {
    AnimeStatus.WATCHING: "watchingInterface",
    AnimeStatus.COMPLETED: "completedInterface",
    AnimeStatus.ON_HOLD: "onHoldInterface",
    AnimeStatus.DROPPED: "droppedInterface",
    AnimeStatus.PLAN: "planInterface",
}


def _list_object_name(status: AnimeStatus) -> str:
    return _LIST_OBJECT_NAMES[status]


_SETTINGS_KEY = "MainWindow"


def _toast(
    parent: Any,
    title: str,
    content: str,
    error: bool = False,
) -> None:
    (InfoBar.error if error else InfoBar.success)(
        title=title,
        content=content,
        orient=Qt.Orientation.Horizontal,
        isClosable=True,
        position=InfoBarPosition.TOP_RIGHT,
        duration=2000,
        parent=parent,
    )


def _status_label(value: str) -> str:
    try:
        return AnimeStatus(value).label
    except ValueError:
        return value


class MainWindow(FluentWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle(AppConfig.app_name())
        asset = str(Path(__file__).parent.parent / "assets" / "anitrack.png")
        self.setWindowIcon(QIcon(asset))
        self._restore_window_state()

        theme = AppConfig.theme()
        self.setMinimumSize(
            theme.get("ui", "window", "min_size", "width", default=960),
            theme.get("ui", "window", "min_size", "height", default=600),
        )

        # Initialize interfaces
        self.homeInterface = HomePage(self)
        self.watchingInterface = ListPage(
            AnimeStatus.WATCHING,
            self,
            object_name=_list_object_name(AnimeStatus.WATCHING),
        )
        self.completedInterface = ListPage(
            AnimeStatus.COMPLETED,
            self,
            object_name=_list_object_name(AnimeStatus.COMPLETED),
        )
        self.onHoldInterface = ListPage(
            AnimeStatus.ON_HOLD,
            self,
            object_name=_list_object_name(AnimeStatus.ON_HOLD),
        )
        self.droppedInterface = ListPage(
            AnimeStatus.DROPPED,
            self,
            object_name=_list_object_name(AnimeStatus.DROPPED),
        )
        self.planInterface = ListPage(
            AnimeStatus.PLAN,
            self,
            object_name=_list_object_name(AnimeStatus.PLAN),
        )
        self.settingsInterface = SettingsPage(self)
        self.aboutInterface = AboutPage(self)

        self.initNavigation()
        self._paint_nav_with_catppuccin()

        self.detailInterface = DetailPage(self)
        self.stackedWidget.addWidget(self.detailInterface)
        self._previous_widget = None

        self._setup_shortcuts()

        # Connect signals
        signalBus.openAnimeDetail.connect(self._on_open_detail)
        signalBus.goBack.connect(self._on_go_back)
        signalBus.libraryAdded.connect(
            lambda a: _toast(self, "Added to library", a.title)
        )
        signalBus.libraryRemoved.connect(
            lambda a: _toast(self, "Removed from library", a.title)
        )
        signalBus.libraryStatusChanged.connect(
            lambda a, s: _toast(
                self, "Status updated", f"{a.title} → {_status_label(s)}"
            )
        )
        signalBus.libraryFavoriteToggled.connect(
            lambda a, v: _toast(self, "Favorited" if v else "Unfavorited", a.title)
        )

    # --- Window State ---
    def _restore_window_state(self) -> None:
        s = QSettings(_SETTINGS_KEY)
        geom = s.value("geometry")
        if geom is not None:
            self.restoreGeometry(geom)
        else:
            theme = AppConfig.theme()
            self.resize(
                theme.get("ui", "window", "default_size", "width", default=1200),
                theme.get("ui", "window", "default_size", "height", default=760),
            )

    def closeEvent(self, a0: Any) -> None:
        self._shutdown()
        s = QSettings(_SETTINGS_KEY)
        s.setValue("geometry", self.saveGeometry())
        s.sync()
        super().closeEvent(a0)

    def _shutdown(self) -> None:
        """Stop background work so the process can exit cleanly."""
        try:
            self.homeInterface._stop_worker("_search_worker")  # noqa: SLF001
        except Exception:
            logger.debug("home search worker cleanup failed", exc_info=True)
        try:
            self.homeInterface._stop_worker("_suggestions_worker")  # noqa: SLF001
        except Exception:
            logger.debug("home suggestions worker cleanup failed", exc_info=True)
        try:
            self.detailInterface._stop_worker()  # noqa: SLF001
        except Exception:
            logger.debug("detail worker cleanup failed", exc_info=True)
        try:
            image_cache.shutdown_image_loader()
        except Exception:
            logger.debug("image loader shutdown failed", exc_info=True)
        try:
            api_client.shutdown_client()
        except Exception:
            logger.debug("api client shutdown failed", exc_info=True)

    # --- Shortcuts ---
    def _setup_shortcuts(self) -> None:
        s = QSettings("Shortcuts")
        default_esc = QKeySequence(QKeySequence.StandardKey.Cancel).toString()
        default_find = QKeySequence(QKeySequence.StandardKey.Find).toString()

        self._esc_action = QAction(self)
        self._esc_action.setShortcut(QKeySequence(s.value("goBack", default_esc)))
        self._esc_action.triggered.connect(self._handle_esc)
        self.addAction(self._esc_action)

        self._search_action = QAction(self)
        self._search_action.setShortcut(
            QKeySequence(s.value("focusSearch", default_find))
        )
        self._search_action.triggered.connect(self._focus_search)
        self.addAction(self._search_action)

        signalBus.shortcutsChanged.connect(self._reload_shortcuts)

    def _reload_shortcuts(self) -> None:
        s = QSettings("Shortcuts")
        self._esc_action.setShortcut(
            QKeySequence(
                s.value(
                    "goBack",
                    QKeySequence(QKeySequence.StandardKey.Cancel).toString(),
                )
            )
        )
        self._search_action.setShortcut(
            QKeySequence(
                s.value(
                    "focusSearch",
                    QKeySequence(QKeySequence.StandardKey.Find).toString(),
                )
            )
        )

    def _handle_esc(self) -> None:
        widget = QApplication.focusWidget()
        if isinstance(widget, QLineEdit) and widget.text():
            widget.clear()
            widget.clearFocus()
            return
        signalBus.goBack.emit()

    def _focus_search(self) -> None:
        current: Any = self.stackedWidget.currentWidget()
        if hasattr(current, "searchEdit"):
            current.searchEdit.setFocus()
            current.searchEdit.selectAll()

    # --- Navigation ---
    def initNavigation(self) -> None:
        self.addSubInterface(
            self.homeInterface, AppConfig.themed_icon("Tv.svg"), "Home"
        )
        self.addSubInterface(
            self.watchingInterface,
            AppConfig.themed_icon("MoviesAndTv.svg"),
            "Watching",
        )
        self.addSubInterface(
            self.completedInterface,
            AppConfig.themed_icon("CalendarCheckmark.svg"),
            "Completed",
        )
        self.addSubInterface(
            self.onHoldInterface,
            AppConfig.themed_icon("Pause.svg"),
            "On Hold",
        )
        self.addSubInterface(
            self.droppedInterface,
            AppConfig.themed_icon("Delete.svg"),
            "Dropped",
        )
        self.addSubInterface(
            self.planInterface,
            AppConfig.themed_icon("CalendarClock.svg"),
            "Plan to Watch",
        )
        self.navigationInterface.addSeparator()
        self.addSubInterface(
            self.settingsInterface,
            AppConfig.themed_icon("Settings.svg"),
            "Settings",
            position=NavigationItemPosition.BOTTOM,
        )
        self.addSubInterface(
            self.aboutInterface,
            AppConfig.themed_icon("Info.svg"),
            "About",
            position=NavigationItemPosition.BOTTOM,
        )
        self.navigationInterface.setCurrentItem(self.homeInterface.objectName())

    def _paint_nav_with_catppuccin(self) -> None:
        panel = self.navigationInterface.panel
        theme = AppConfig.theme()
        icon_size = theme.get("ui", "tool_button_icon_size", default=24)

        # 1. Update the background styling via QSS
        dark_qss = (
            'NavigationPanel[menu="true"],'
            'NavigationPanel[menu="false"] {'
            "   background-color: #292c3c;"
            "   border: none;"
            "}"
        )
        light_qss = (
            'NavigationPanel[menu="true"],'
            'NavigationPanel[menu="false"] {'
            "   background-color: #e6e9ef;"
            "   border: none;"
            "}"
        )
        panel.setProperty("darkCustomQss", dark_qss)
        panel.setProperty("lightCustomQss", light_qss)
        style = panel.style()
        if style is not None:
            style.polish(panel)

        # 2. Safely monkey-patch drawIcon to override the hardcoded 16x16 size
        for child in panel.findChildren(QWidget):
            for cls in child.__class__.__mro__:
                # Find the parent class that handles the painting
                if cls.__name__ == "NavigationPushButton":
                    mod = sys.modules.get(cls.__module__)

                    # Ensure we only patch it once
                    if (
                        mod
                        and hasattr(mod, "drawIcon")
                        and not hasattr(mod, "_original_drawIcon")
                    ):
                        mod._original_drawIcon = mod.drawIcon

                        def custom_drawIcon(icon, painter, rect, *args, **kwargs):
                            # Intercept the hardcoded 16x16 rectangle and resize it
                            if (
                                icon_size != 16
                                and isinstance(rect, QRectF)
                                and rect.width() == 16
                                and rect.height() == 16
                            ):
                                center = rect.center()
                                rect.setWidth(icon_size)
                                rect.setHeight(icon_size)
                                rect.moveCenter(
                                    center
                                )  # Keeps it perfectly aligned with the text

                            # Pass execution back to the original function
                            mod._original_drawIcon(icon, painter, rect, *args, **kwargs)

                        mod.drawIcon = custom_drawIcon
                    break

    # --- Detail Page ---
    def _on_open_detail(self, anime: Anime) -> None:
        if not isinstance(anime, Anime):
            logger.warning("openAnimeDetail received non-Anime object")
            return
        if self.stackedWidget.currentWidget() != self.detailInterface:
            self._previous_widget = self.stackedWidget.currentWidget()
        self.detailInterface.load_anime(anime)
        self.stackedWidget.setCurrentWidget(self.detailInterface)

    def _on_go_back(self) -> None:
        if self._previous_widget is not None:
            self.stackedWidget.setCurrentWidget(self._previous_widget)
