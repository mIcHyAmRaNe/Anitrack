from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

LATTE: dict[str, str] = {
    "base": "#eff1f5",
    "mantle": "#e6e9ef",
    "crust": "#dce0e8",
    "surface0": "#ccd0da",
    "surface1": "#bcc0cc",
    "surface2": "#acb0be",
    "overlay0": "#9ca0b0",
    "overlay1": "#8c8fa1",
    "overlay2": "#7c7f93",
    "text": "#4c4f69",
    "subtext1": "#5c5f77",
    "subtext0": "#6c6f85",
    "rosewater": "#dc8a78",
    "flamingo": "#dd7878",
    "pink": "#ea76cb",
    "mauve": "#8839ef",
    "red": "#d20f39",
    "maroon": "#e64553",
    "peach": "#fe640b",
    "yellow": "#df8e1d",
    "green": "#40a02b",
    "teal": "#179299",
    "sky": "#04a5e5",
    "sapphire": "#209fb5",
    "blue": "#1e66f5",
    "lavender": "#7287fd",
}

FRAPPE: dict[str, str] = {
    "base": "#303446",
    "mantle": "#292c3c",
    "crust": "#232634",
    "surface0": "#414559",
    "surface1": "#51576d",
    "surface2": "#626880",
    "overlay0": "#737994",
    "overlay1": "#838ba7",
    "overlay2": "#949cbb",
    "text": "#c6d0f5",
    "subtext1": "#b5bfe2",
    "subtext0": "#a5adce",
    "rosewater": "#f2d5cf",
    "flamingo": "#eebebe",
    "pink": "#f4b8e4",
    "mauve": "#ca9ee6",
    "red": "#e78284",
    "maroon": "#ea999c",
    "peach": "#ef9f76",
    "yellow": "#e5c890",
    "green": "#a6d189",
    "teal": "#81c8be",
    "sky": "#99d1db",
    "sapphire": "#85c1dc",
    "blue": "#8caaee",
    "lavender": "#babbf1",
}


@dataclass(frozen=True)
class Flavor:
    name: Literal["light", "dark"]
    surface: str
    surface_alt: str
    surface_elevated: str
    text: str
    text_muted: str
    accent: str
    border: str
    qfw_theme: str


LATTE_FLAVOR = Flavor(
    name="light",
    surface=LATTE["base"],
    surface_alt=LATTE["mantle"],
    surface_elevated=LATTE["crust"],
    text=LATTE["text"],
    text_muted=LATTE["subtext1"],
    accent=LATTE["mauve"],
    border=LATTE["surface1"],
    qfw_theme="Light",
)

FRAPPE_FLAVOR = Flavor(
    name="dark",
    surface=FRAPPE["base"],
    surface_alt=FRAPPE["mantle"],
    surface_elevated=FRAPPE["crust"],
    text=FRAPPE["text"],
    text_muted=FRAPPE["subtext1"],
    accent=FRAPPE["mauve"],
    border=FRAPPE["surface1"],
    qfw_theme="Dark",
)


def flavor_for(name: str) -> Flavor:
    match name:
        case "dark":
            return FRAPPE_FLAVOR
        case "light":
            return LATTE_FLAVOR
        case _:
            raise ValueError(f"Unknown flavor: {name!r} (expected 'dark' or 'light')")


def palette_for(name: str) -> dict[str, str]:
    match name:
        case "dark":
            return FRAPPE
        case "light":
            return LATTE
        case _:
            raise ValueError(f"Unknown flavor: {name!r} (expected 'dark' or 'light')")
