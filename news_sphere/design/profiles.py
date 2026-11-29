"""Premium editorial palettes, typography, and layout choices."""

from __future__ import annotations

from dataclasses import dataclass
from itertools import product


@dataclass(frozen=True)
class Palette:
    palette_id: str
    background: str
    surface: str
    foreground: str
    muted: str
    accent: str
    accent_secondary: str


@dataclass(frozen=True)
class DesignProfile:
    profile_id: str
    palette: Palette
    layout_id: str
    typography: str


PALETTES = (
    Palette("midnight_cyan", "#081923", "#102B3A", "#F4F5F1", "#A9BBC4", "#48E2C0", "#91C9F7"),
    Palette("paper_ink", "#F1EBDD", "#E5DCCB", "#17212A", "#596168", "#B54731", "#DBA74B"),
    Palette("violet_amber", "#19152A", "#29233F", "#F8F4EE", "#B5ACC4", "#FFC15A", "#C6A5FF"),
    Palette("forest_copper", "#10241E", "#21392F", "#F3F0E7", "#AEBBAF", "#E6A277", "#A8D68B"),
    Palette("cobalt_lime", "#101D3B", "#1B2D52", "#F4F6F4", "#AEB9CE", "#B7E46B", "#69C7E8"),
    Palette("oxblood_cream", "#321B22", "#492832", "#F8F0E5", "#CEBFC0", "#E4B979", "#E98772"),
)

LAYOUTS = ("editorial_card", "side_column", "top_band", "open_grid")
TYPOGRAPHIES = ("serif", "sans")

DESIGN_PROFILES = tuple(
    DesignProfile(
        profile_id=f"{palette.palette_id}_{layout}_{typography}",
        palette=palette,
        layout_id=layout,
        typography=typography,
    )
    for palette, layout, typography in product(PALETTES, LAYOUTS, TYPOGRAPHIES)
)
