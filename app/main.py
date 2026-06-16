from __future__ import annotations

import signal
import sys
import traceback

from loguru import logger
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QColor, QFont
from PyQt6.QtWidgets import QApplication
from qfluentwidgets import FluentTranslator, Theme, setTheme, setThemeColor

from .config.app_config import AppConfig
from .theme import FRAPPE_FLAVOR
from .ui.main_window import MainWindow
from .ui.style_sheet import StyleSheet


def _excepthook(exc_type, exc_value, exc_tb) -> None:
    logger.critical(
        "Unhandled exception:\n{}",
        "".join(traceback.format_exception(exc_type, exc_value, exc_tb)),
    )


class _Application(QApplication):
    def notify(self, a0, a1) -> bool:  # type: ignore[override]
        if a1 is None:
            return False
        try:
            return super().notify(a0, a1)
        except Exception:
            logger.critical(
                "Unhandled Qt exception in {}:{}",
                type(a0).__name__,
                a1.type(),
            )
            traceback.print_exc()
            return False


def main() -> int:
    sys.excepthook = _excepthook

    logger.remove()
    if sys.stderr is not None:
        logger.add(
            sys.stderr,
            format="<level>{level:7}</level> | <cyan>{name}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
            colorize=True,
            level="DEBUG",
        )
    log_dir = AppConfig.logs_dir()
    log_file = log_dir / "anitrack.log"
    logger.add(
        str(log_file),
        format="{time:YYYY-MM-DD HH:mm:ss} | {level:7} | {name}:{line} - {message}",
        level="ERROR",
        rotation="10 MB",
        retention=3,
    )
    logger.info("Starting {}", AppConfig.app_name())

    QApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )

    app = _Application(sys.argv)
    app.setApplicationName(AppConfig.app_name())
    app.setOrganizationName(AppConfig.app_name().lower())
    app.installTranslator(FluentTranslator())
    app.setFont(QFont(AppConfig.font_family(), AppConfig.font_size()))

    setTheme(Theme.DARK)
    setThemeColor(QColor(FRAPPE_FLAVOR.accent))

    # Ctrl+C (SIGINT) should trigger Qt to quit cleanly through the main
    # window instead of aborting the process. Fall back to SIG_DFL if
    # running in an environment where a quit handler isn't safe.
    def _sigint_handler(*_args) -> None:
        logger.info("SIGINT received, requesting quit")
        app.quit()

    try:
        signal.signal(signal.SIGINT, _sigint_handler)
    except (ValueError, OSError):
        signal.signal(signal.SIGINT, signal.SIG_DFL)

    window = MainWindow()
    StyleSheet.MAIN.apply(window)
    window.show()

    # If the event loop exits via QApplication.quit() triggered elsewhere
    # (e.g. SIGINT handler above, OS shutdown, or taskbar close), make sure
    # background work (workers, image/network IO) is stopped before return.
    def _on_about_to_quit() -> None:
        window._shutdown()  # noqa: SLF001

    app.aboutToQuit.connect(_on_about_to_quit)

    ret = app.exec()
    logger.info("Shutting down")
    return ret


if __name__ == "__main__":
    sys.exit(main())
