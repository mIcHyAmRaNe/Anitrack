# AGENTS.md
Drop-in operating instructions for coding agents. Read this file before every task.

**Working code only. Finish the job. Plausibility is not correctness.**

---

## Package management

- This project uses **uv** for all package management.
- Never run commands directly (`python`, `pytest`, etc.).
- Always prefix commands with `uv run <command>`.
- Example: `uv run python script.py` not `python script.py`.

---

## Build, lint, test

```bash
uv sync                          # install deps (required first time)
uv run ruff check                # lint
uv run python smoke_test.py      # headless import + window build test
uv run python behavior_test.py   # end-to-end behavior test (no network)
uv run python build.py           # builds dist/Anitrack.exe via PyInstaller
```

- No formal test framework. The two `*_test.py` files are standalone scripts.
- Both tests run headless (`QT_QPA_PLATFORM=offscreen`) and never hit the network.
- CI runs on **Windows only** (`.github/workflows/ci.yml`): `lint` job → `build` job.
- `Anitrack.spec` exists alongside `build.py` — `build.py` regenerates it each run.

---

## Architecture

```
main.py → app/main.py (entry point)
app/
  config/     AppConfig (hardcoded defaults) + cfg (QConfig user prefs)
  models/     Anime dataclass, Library singleton, AnimeStatus, STATUS_ICONS
  services/   Jikan API client (httpx + diskcache), image cache (QNetworkAccessManager)
  resources/
    qss/      Catppuccin Latte/Frappé QSS files (dark/light/main.qss)
  theme/      Catppuccin palette + JSON-driven numeric UI config
  ui/
    main_window.py    Top-level FluentWindow
    signal_bus.py     signalBus singleton for cross-component signals
    style_sheet.py    qfluentwidgets StyleSheetBase enum (Theme -> QSS path)
    workers.py        QThread workers for search, suggestions, detail fetch
    pages/            home, list, detail, settings, about
    widgets/          base_card, anime_card, character_card, etc.
```

- **Catppuccin theming** (Catppuccin Latte / Frappé via qfluentwidgets):
  - Colors / fonts / paddings / borders live in `app/resources/qss/{dark,light}/main.qss`,
    loaded through `StyleSheet.MAIN` (an `app.ui.style_sheet.StyleSheetBase` enum) and
    applied to `MainWindow`. Theme-aware placeholders (`--ThemeColorPrimary`)
    are resolved by qfw's `renderQss()`. Toggling `setTheme()` propagates QSS
    automatically through `styleSheetManager`.
  - The accent color is set programmatically in `app/main.py` via
    `setThemeColor(QColor(flavor_for(dark_or_light).accent))` — Catppuccin
    mauve (`#ca9ee6` dark / `#8839ef` light).
  - Qt-side numerics that QSS can't drive (fixed sizes, contents margins,
    `setBorderRadius` on qfw widgets) live in `app/theme/theme.json` and
    are read via `AppConfig.theme().get(...) -> ...`.
  - Page-level targeting uses `QWidget#homeInterface`, `QWidget#settingsInterface`,
    `QWidget#animeDetailInterface`, `QWidget#aboutInterface`, `QWidget#listInterface`.
    Per-element styling uses dynamic properties (`role`, `selected`) rather than
    per-widget QSS files.
- **Signal bus**: `app/ui/signal_bus.py` — `signalBus` is the global singleton. Components communicate via its signals (libraryChanged, openAnimeDetail, goBack, etc.).
- **Library**: Singleton via `get_library()`. Stored at platform-specific path: `%LOCALAPPDATA%/anitrack/library.json` (Windows) or `~/.local/share/anitrack/library.json` (Linux). Atomic writes via tempfile + `os.replace`.
- **API**: Jikan v4 (unofficial MyAnimeList API). `JikanClient` is a singleton via `client()`. Disk-cached responses via `diskcache` in platform cache dir. Rate-limited with exponential backoff. Uses `httpx` (sync client).
- **Image cache**: `ImageLoader` singleton via `image_loader()`. Uses `QNetworkAccessManager` for async fetches. File-based disk cache with 30-day eviction.
- **Workers**: `SearchWorker`, `SuggestionsWorker`, `FetchDetailWorker` in `app/ui/workers.py` — all QThread subclasses. API calls run off the main thread.
- **Entry point**: `pyproject.toml` defines `anitrack = "app.main:main"`.

## Adding new theme values

- Need a **color, gradient, font, padding, or border**? Edit `app/resources/qss/{dark,light}/main.qss`.
  Use the existing `--ThemeColorPrimary`, `--FontFamilies`, or `--ThemeColorDark1..3/--ThemeColorLight1..3`
  placeholders for theme-aware values. Add new selectors like `MyNewWidget` or
  `QWidget#myInterface MyNewWidget` as needed.
- Need a **`setFixedSize`/`setContentsMargins`/`setBorderRadius` value or a counter**? Add a new
  entry under the right scope in `app/theme/theme.json` and read it via
  `AppConfig.theme().get("ui", "...", "your_key", default=...)`. Per-call defaults are
  mandatory so we keep working if the JSON is missing a key.
- When you add a new page, give it an `objectName` (`self.setObjectName("myInterface")`)
  so its transparency / global styling flows from the `QWidget#myInterface` selector.

---

## Configuration

- `AppConfig` (`app/config/app_config.py`) holds hardcoded defaults for app metadata, API settings, and path utilities. Also exposes `AppConfig.theme()` as the entry point to `app/theme/theme.json`. No file I/O — all values are constants or memoized loaders.
- `theme.json` (`app/theme/theme.json`) holds Qt-side numerics that QSS cannot express — `setFixedSize`, `setContentsMargins`, `setBorderRadius` (qfw widgets), and similar layout primitives. Read via `AppConfig.theme().get(...)`. `app/theme/__init__.py` re-exports the loader; `app/theme/catppuccin.py` holds the Latte/Frappé palette; `app/theme/loader.py` parses the JSON once and caches it.
- `cfg` (`app/config/settings.py`) holds runtime user preferences (download cover toggle, local anime folders). Managed by `qfluentwidgets`.
- There is no `config/config.json` and no custom theme system.
