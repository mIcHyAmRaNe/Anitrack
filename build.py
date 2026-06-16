"""Build a distributable executable with PyInstaller."""

import subprocess
import sys


def main() -> int:
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",
        "--windowed",
        "--name=Anitrack",
        "--hidden-import=PyQt6.sip",
        "--collect-all=qfluentwidgets",
        # Bundle theme assets so the bundled exe can read them from sys._MEIPASS.
        "--add-data=app/theme/theme.json;app/theme/",
        "--add-data=app/resources/qss;app/resources/qss/",
        "--noconfirm",
        "--clean",
        "main.py",
    ]
    print("Running:", " ".join(cmd))
    return subprocess.call(cmd)


if __name__ == "__main__":
    raise SystemExit(main())
