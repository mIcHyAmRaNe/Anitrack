from __future__ import annotations

from dataclasses import asdict, dataclass, field
from enum import Enum
from functools import partial
from typing import Any

from loguru import logger

from ..config.app_config import AppConfig


class AnimeStatus(str, Enum):
    WATCHING = "watching"
    COMPLETED = "completed"
    ON_HOLD = "on_hold"
    DROPPED = "dropped"
    PLAN = "plan_to_watch"

    @property
    def label(self) -> str:
        return _STATUS_LABELS[self]


_STATUS_LABELS: dict[AnimeStatus, str] = {
    AnimeStatus.WATCHING: "Watching",
    AnimeStatus.COMPLETED: "Completed",
    AnimeStatus.ON_HOLD: "On Hold",
    AnimeStatus.DROPPED: "Dropped",
    AnimeStatus.PLAN: "Plan to Watch",
}

STATUS_ICONS = {
    AnimeStatus.WATCHING.value: AppConfig.themed_icon("MoviesAndTv.svg"),
    AnimeStatus.COMPLETED.value: AppConfig.themed_icon("CalendarCheckmark.svg"),
    AnimeStatus.ON_HOLD.value: AppConfig.themed_icon("Pause.svg"),
    AnimeStatus.DROPPED.value: AppConfig.themed_icon("Delete.svg"),
    AnimeStatus.PLAN.value: AppConfig.themed_icon("CalendarClock.svg"),
}


def validate_mal_id(mal_id: Any) -> int:
    if isinstance(mal_id, bool) or not isinstance(mal_id, int):
        raise TypeError(f"mal_id must be an int, got {type(mal_id).__name__}")
    if mal_id <= 0:
        raise ValueError(f"mal_id must be positive, got {mal_id}")
    return mal_id


def _validate_title(title: Any) -> str:
    if not isinstance(title, str):
        raise TypeError(f"title must be a str, got {type(title).__name__}")
    if not title.strip():
        raise ValueError("title must not be empty")
    return title


def _coerce_optional(value: Any, type_cast: type, default: Any = None) -> Any | None:
    if value is None:
        return None
    try:
        result = type_cast(value)
    except (ValueError, TypeError):
        return default
    if isinstance(result, (int, float)) and result < 0:
        return default
    return result


def _coerce_str(value: Any) -> str:
    return "" if value is None else str(value)


def _coerce_str_list(value: Any) -> list[str]:
    if not isinstance(value, (list, tuple)):
        return []
    return [s for v in value if v is not None and (s := str(v).strip())]


def jpg_url_from_jikan(data: dict[str, Any]) -> str:
    images = data.get("images") if isinstance(data, dict) else None
    jpg = (images or {}).get("jpg") if isinstance(images, dict) else {}
    if not isinstance(jpg, dict):
        return ""
    return jpg.get("large_image_url") or jpg.get("image_url") or ""


def _year_from_jikan(data: dict[str, Any]) -> int | None:
    aired = data.get("aired") if isinstance(data, dict) else None
    if not isinstance(aired, dict):
        return None
    aired_from = aired.get("from") or ""
    if (
        not isinstance(aired_from, str)
        or len(aired_from) < 4
        or not aired_from[:4].isdigit()
    ):
        return None
    return int(aired_from[:4])


def _title_from_jikan(data: dict[str, Any]) -> str:
    title = data.get("title_english") or data.get("title") or ""
    if title:
        return title
    for entry in data.get("titles") or []:
        if isinstance(entry, dict) and entry.get("title"):
            title = entry["title"]
            break
    return title


def _genres_from_jikan(data: dict[str, Any]) -> list[str]:
    return [
        g.get("name")
        for g in (data.get("genres") or [])
        if isinstance(g, dict) and g.get("name")
    ]


_COMMON_FIELDS: dict[str, Any] = {
    "url": _coerce_str,
    "episodes": partial(_coerce_optional, type_cast=int),
    "status": _coerce_str,
    "score": partial(_coerce_optional, type_cast=float),
    "synopsis": _coerce_str,
}


@dataclass
class Anime:
    mal_id: int
    title: str
    image_url: str = ""
    url: str = ""
    episodes: int | None = None
    anime_type: str = ""
    status: str = ""
    score: float | None = None
    synopsis: str = ""
    genres: list[str] = field(default_factory=list)
    year: int | None = None
    tracking_status: str = AnimeStatus.PLAN.value
    favorite: bool = False
    progress: int = 0
    user_score: float | None = None
    notes: str = ""
    added_at: str = ""
    updated_at: str = ""

    def __post_init__(self) -> None:
        self.mal_id = validate_mal_id(self.mal_id)
        self.title = _validate_title(self.title)

    @classmethod
    def from_jikan(cls, data: dict[str, Any]) -> Anime:
        if not isinstance(data, dict):
            raise TypeError(f"from_jikan expects a dict, got {type(data).__name__}")
        mal_id = data.get("mal_id")
        if mal_id is None:
            raise ValueError("Jikan data missing required field 'mal_id'")
        title = _title_from_jikan(data)
        if not title:
            logger.warning("Jikan entry mal_id={} has no usable title", mal_id)
            title = "Unknown"
        kwargs = {f: c(data.get(f)) for f, c in _COMMON_FIELDS.items()}
        return cls(
            mal_id=validate_mal_id(mal_id),
            title=title,
            image_url=jpg_url_from_jikan(data),
            anime_type=_coerce_str(data.get("type")),
            genres=_genres_from_jikan(data),
            year=_year_from_jikan(data),
            **kwargs,
        )

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Anime:
        if not isinstance(data, dict):
            raise TypeError(f"from_dict expects a dict, got {type(data).__name__}")
        for field_name in ("mal_id", "title"):
            if field_name not in data:
                raise KeyError(f"Missing required field '{field_name}'")
        kwargs = {f: c(data.get(f)) for f, c in _COMMON_FIELDS.items()}
        return cls(
            mal_id=validate_mal_id(data["mal_id"]),
            title=_validate_title(data["title"]),
            image_url=_coerce_str(data.get("image_url")),
            anime_type=_coerce_str(data.get("anime_type")),
            genres=_coerce_str_list(data.get("genres")),
            year=_coerce_optional(data.get("year"), int),
            tracking_status=_coerce_str(data.get("tracking_status"))
            or AnimeStatus.PLAN.value,
            favorite=bool(data.get("favorite", False)),
            progress=_coerce_optional(data.get("progress"), int) or 0,
            user_score=_coerce_optional(data.get("user_score"), float),
            notes=_coerce_str(data.get("notes")),
            added_at=_coerce_str(data.get("added_at")),
            updated_at=_coerce_str(data.get("updated_at")),
            **kwargs,
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
