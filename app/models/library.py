import json
import os
import tempfile
from collections.abc import Iterable
from datetime import datetime
from pathlib import Path

from loguru import logger

from ..config.app_config import AppConfig
from .anime import Anime, AnimeStatus, validate_mal_id


def _library_path() -> Path:
    return AppConfig.data_dir() / "library.json"


def library_path() -> Path:
    return _library_path()


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _parse_iso_timestamp(iso: str) -> float:
    try:
        return datetime.fromisoformat(iso).timestamp() if iso else 0.0
    except (ValueError, TypeError):
        return 0.0


class Library:
    def __init__(self) -> None:
        self._items: dict[int, Anime] = {}
        self._load()

    def _load(self) -> None:
        path = _library_path()
        if not path.exists():
            return
        try:
            raw = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            logger.warning("Failed to load library from {}: {}", path, e)
            return
        items = raw.get("items", [])
        if not isinstance(items, list):
            logger.warning("Library file has invalid 'items' field, expected list")
            return
        for entry in items:
            try:
                anime = Anime.from_dict(entry)
            except (KeyError, TypeError, ValueError):
                continue
            self._items[anime.mal_id] = anime

    def save(self) -> None:
        path = _library_path()
        payload = {"version": 1, "items": [a.to_dict() for a in self._items.values()]}
        fd, tmp = tempfile.mkstemp(
            prefix="library_", suffix=".json", dir=str(path.parent)
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
            os.replace(tmp, path)
        except Exception:
            logger.error("Failed to save library to {}", path)
            if os.path.exists(tmp):
                os.unlink(tmp)
            raise

    def all(self) -> list[Anime]:
        return self._sort(self._items.values())

    def get(self, mal_id: int) -> Anime | None:
        return self._items.get(validate_mal_id(mal_id))

    def in_status(self, status: AnimeStatus) -> list[Anime]:
        if not isinstance(status, AnimeStatus):
            raise TypeError(
                f"status must be an AnimeStatus, got {type(status).__name__}"
            )
        items = [a for a in self._items.values() if a.tracking_status == status.value]
        return self._sort(items)

    def favorites(self) -> list[Anime]:
        return self._sort(a for a in self._items.values() if a.favorite)

    def count(self) -> int:
        return len(self._items)

    def path(self) -> Path:
        return _library_path()

    def load_from(self, path: str | Path) -> int:
        path = Path(path)
        raw = json.loads(path.read_text(encoding="utf-8"))
        items = raw.get("items", [])
        if not isinstance(items, list):
            raise ValueError("Invalid library file: 'items' must be a list")
        loaded: dict[int, Anime] = {}
        for entry in items:
            anime = Anime.from_dict(entry)
            loaded[anime.mal_id] = anime
        self._items = loaded
        self.save()
        return len(loaded)

    @staticmethod
    def _sort(items: Iterable[Anime]) -> list[Anime]:
        return sorted(
            items, key=lambda a: (not a.favorite, -_parse_iso_timestamp(a.added_at))
        )

    def _touch(self, mal_id: int, fields: dict[str, object]) -> Anime | None:
        anime = self._items.get(validate_mal_id(mal_id))
        if anime is None:
            return None
        for field_name, value in fields.items():
            setattr(anime, field_name, value)
        anime.updated_at = _now_iso()
        self.save()
        return anime

    def add(
        self, anime: Anime, status: AnimeStatus, *, favorite: bool = False
    ) -> Anime:
        if not isinstance(anime, Anime):
            raise TypeError(
                f"anime must be an Anime instance, got {type(anime).__name__}"
            )
        if not isinstance(status, AnimeStatus):
            raise TypeError(
                f"status must be an AnimeStatus, got {type(status).__name__}"
            )
        existing = self._items.get(anime.mal_id)
        if existing is None:
            now = _now_iso()
            anime.added_at = now
            anime.updated_at = now
            anime.tracking_status = status.value
            anime.favorite = favorite
            self._items[anime.mal_id] = anime
        else:
            existing.tracking_status = status.value
            existing.favorite = existing.favorite or favorite
            existing.updated_at = _now_iso()
            anime = existing
        self.save()
        return anime

    def remove(self, mal_id: int) -> bool:
        mal_id = validate_mal_id(mal_id)
        if mal_id not in self._items:
            return False
        del self._items[mal_id]
        self.save()
        return True

    def set_status(self, mal_id: int, status: AnimeStatus) -> None:
        if not isinstance(status, AnimeStatus):
            raise TypeError(
                f"status must be an AnimeStatus, got {type(status).__name__}"
            )
        self._touch(mal_id, {"tracking_status": status.value})

    def toggle_favorite(self, mal_id: int) -> bool:
        mal_id = validate_mal_id(mal_id)
        anime = self._items.get(mal_id)
        if anime is None:
            return False
        anime.favorite = not anime.favorite
        anime.updated_at = _now_iso()
        self.save()
        return anime.favorite

    def set_favorite(self, mal_id: int, value: bool) -> None:
        if not isinstance(value, bool):
            raise TypeError(f"value must be a bool, got {type(value).__name__}")
        self._touch(mal_id, {"favorite": value})

    def update(self, anime: Anime) -> None:
        if not isinstance(anime, Anime):
            raise TypeError(
                f"anime must be an Anime instance, got {type(anime).__name__}"
            )
        if anime.mal_id not in self._items:
            return
        anime.updated_at = _now_iso()
        self._items[anime.mal_id] = anime
        self.save()


_library: Library | None = None


def get_library() -> Library:
    global _library
    if _library is None:
        _library = Library()
    return _library
