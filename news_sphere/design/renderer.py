"""Branded 4:5 editorial graphics rendered entirely with Pillow."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from news_sphere.content.models import GeneratedContent
from news_sphere.design.profiles import DesignProfile
from news_sphere.interfaces.models import GeneratedAsset, NewsStory

CANVAS_SIZE = (1080, 1350)


class PillowGraphicsRenderer:
    def __init__(self, *, output_dir: str | Path = "outputs"):
        self.output_dir = Path(output_dir)

    def render_single(self, content: GeneratedContent, story: NewsStory, profile: DesignProfile) -> GeneratedAsset:
        path = self.output_dir / story.story_id / "single.png"
        image = self._render(
            headline=content.headline,
            deck=content.single_image_deck,
            label=_category(story),
            source_names=content.source_names,
            profile=profile,
            variant_label="SINGLE IMAGE BRIEF",
            page_label=None,
            output_path=path,
        )
        return GeneratedAsset(str(path), "image/png", f"News Sphere 24/7 single image: {content.headline}")

    def render_carousel(self, content: GeneratedContent, story: NewsStory, profile: DesignProfile) -> tuple[GeneratedAsset, ...]:
        assets: list[GeneratedAsset] = []
        for slide in content.carousel_slides:
            path = self.output_dir / story.story_id / f"carousel_{slide.index:02d}.png"
            self._render(
                headline=slide.headline,
                deck=slide.body,
                label=slide.label or _category(story),
                source_names=content.source_names,
                profile=profile,
                variant_label="NEWS SPHERE 24/7 · EDITORIAL",
                page_label=f"{slide.index:02d} / 05",
                output_path=path,
            )
            assets.append(GeneratedAsset(str(path), "image/png", f"News Sphere 24/7 carousel slide {slide.index}: {slide.headline}"))
        return tuple(assets)

    def _render(
        self,
        *,
        headline: str,
        deck: str,
        label: str,
        source_names: tuple[str, ...],
        profile: DesignProfile,
        variant_label: str,
        page_label: str | None,
        output_path: Path,
    ) -> Image.Image:
        palette = profile.palette
        image = Image.new("RGB", CANVAS_SIZE, palette.background)
        draw = ImageDraw.Draw(image)
        _draw_layout(draw, profile)
        _draw_brand(draw, profile)

        margin_x = 88 if profile.layout_id != "side_column" else 254
        content_width = CANVAS_SIZE[0] - margin_x - 88
        label_y = 232 if profile.layout_id != "top_band" else 280
        label_font = _font(22, "sans", True)
        draw.text((margin_x, label_y), label.upper()[:44], font=label_font, fill=palette.accent)
        draw.text((margin_x, label_y + 40), variant_label, font=_font(16, "sans", False), fill=palette.muted)
        if page_label:
            draw.text((CANVAS_SIZE[0] - 190, label_y + 37), page_label, font=_font(20, "sans", True), fill=palette.accent_secondary)

        headline_top = label_y + 102
        headline_height = 458 if profile.layout_id != "side_column" else 480
        headline_font_size = 82 if profile.typography == "serif" else 76
        title_end = _draw_fitted_text(
            draw,
            headline,
            x=margin_x,
            y=headline_top,
            max_width=content_width,
            max_height=headline_height,
            max_font_size=headline_font_size,
            min_font_size=46,
            max_lines=5,
            face=profile.typography,
            bold=profile.typography == "sans",
            color=palette.foreground,
            spacing=8,
        )
        divider_y = min(title_end + 36, 875)
        draw.rounded_rectangle((margin_x, divider_y, margin_x + 112, divider_y + 7), radius=3, fill=palette.accent)
        _draw_fitted_text(
            draw,
            deck,
            x=margin_x,
            y=divider_y + 34,
            max_width=content_width,
            max_height=max(180, 1070 - divider_y),
            max_font_size=34,
            min_font_size=22,
            max_lines=5,
            face="sans",
            bold=False,
            color=palette.muted,
            spacing=8,
        )

        _draw_source_credit(draw, source_names, profile)
        draw.text((88, 1294), "INDEPENDENTLY SOURCED · EDITORIAL REVIEW REQUIRED", font=_font(14, "sans", True), fill=palette.muted)
        if page_label:
            draw.text((CANVAS_SIZE[0] - 166, 1280), page_label, font=_font(20, "sans", True), fill=palette.accent)

        output_path.parent.mkdir(parents=True, exist_ok=True)
        image.save(output_path, format="PNG", optimize=True)
        return image


def _draw_layout(draw: ImageDraw.ImageDraw, profile: DesignProfile) -> None:
    palette = profile.palette
    width, height = CANVAS_SIZE
    draw.rectangle((0, 0, width, 14), fill=palette.accent)
    if profile.layout_id == "editorial_card":
        draw.rounded_rectangle((42, 186, width - 42, height - 88), radius=30, fill=palette.surface)
        draw.arc((width - 278, 50, width + 92, 420), 100, 280, fill=palette.accent_secondary, width=4)
        draw.ellipse((width - 198, 163, width - 178, 183), fill=palette.accent)
    elif profile.layout_id == "side_column":
        draw.rectangle((0, 0, 174, height), fill=palette.surface)
        draw.line((174, 190, 174, 1160), fill=palette.accent, width=3)
        for y in range(240, 1140, 36):
            draw.ellipse((72, y, 78, y + 6), fill=palette.accent_secondary)
        draw.ellipse((32, 180, 142, 290), outline=palette.accent, width=2)
    elif profile.layout_id == "top_band":
        draw.rectangle((0, 14, width, 194), fill=palette.surface)
        draw.rectangle((0, 190, width, 198), fill=palette.accent_secondary)
        draw.ellipse((width - 215, 26, width - 95, 146), outline=palette.accent, width=3)
    else:
        for x in range(850, width, 28):
            draw.line((x, 236, x, 1110), fill=palette.surface, width=1)
        for y in range(236, 1110, 28):
            draw.line((850, y, width - 40, y), fill=palette.surface, width=1)
        draw.line((830, 215, 830, 1120), fill=palette.accent, width=3)
        draw.ellipse((812, 296, 848, 332), fill=palette.accent_secondary)


def _draw_brand(draw: ImageDraw.ImageDraw, profile: DesignProfile) -> None:
    palette = profile.palette
    draw.ellipse((76, 68, 130, 122), outline=palette.accent, width=3)
    draw.ellipse((84, 76, 122, 114), outline=palette.accent_secondary, width=2)
    draw.arc((68, 78, 138, 112), 0, 180, fill=palette.accent_secondary, width=2)
    draw.ellipse((111, 71, 121, 81), fill=palette.accent)
    draw.text((148, 70), "NEWS SPHERE", font=_font(25, "sans", True), fill=palette.foreground)
    draw.text((148, 101), "24 / 7", font=_font(15, "sans", True), fill=palette.accent)
    draw.line((76, 151, CANVAS_SIZE[0] - 76, 151), fill=palette.surface, width=2)


def _draw_source_credit(draw: ImageDraw.ImageDraw, source_names: tuple[str, ...], profile: DesignProfile) -> None:
    palette = profile.palette
    draw.line((80, 1167, CANVAS_SIZE[0] - 80, 1167), fill=palette.surface if profile.layout_id != "top_band" else palette.accent_secondary, width=2)
    draw.text((88, 1182), "SOURCES", font=_font(14, "sans", True), fill=palette.accent)
    credits = " · ".join(dict.fromkeys(name.upper() for name in source_names))[:88]
    _draw_fitted_text(
        draw,
        credits,
        x=88,
        y=1207,
        max_width=CANVAS_SIZE[0] - 176,
        max_height=36,
        max_font_size=19,
        min_font_size=13,
        max_lines=1,
        face="sans",
        bold=True,
        color=palette.foreground,
        spacing=0,
    )


def _draw_fitted_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    *,
    x: int,
    y: int,
    max_width: int,
    max_height: int,
    max_font_size: int,
    min_font_size: int,
    max_lines: int,
    face: str,
    bold: bool,
    color: str,
    spacing: int,
) -> int:
    value = " ".join(text.split())
    for size in range(max_font_size, min_font_size - 1, -2):
        font = _font(size, face, bold)
        lines, overflow = _wrap(value, font, draw, max_width)
        line_height = _line_height(draw, font)
        if len(lines) <= max_lines and len(lines) * line_height + max(0, len(lines) - 1) * spacing <= max_height and not overflow:
            break
    else:
        font = _font(min_font_size, face, bold)
        lines, overflow = _wrap(value, font, draw, max_width)
        if len(lines) > max_lines or overflow:
            lines = lines[:max_lines]
            lines[-1] = _ellipsize(lines[-1], font, draw, max_width)

    draw.multiline_text((x, y), "\n".join(lines), font=font, fill=color, spacing=spacing, align="left")
    return y + len(lines) * _line_height(draw, font) + max(0, len(lines) - 1) * spacing


def _wrap(text: str, font: ImageFont.FreeTypeFont | ImageFont.ImageFont, draw: ImageDraw.ImageDraw, max_width: int) -> tuple[list[str], bool]:
    words = text.split()
    if not words:
        return [""], False
    lines: list[str] = []
    current = words[0]
    overflow = False
    for word in words[1:]:
        candidate = f"{current} {word}"
        if draw.textbbox((0, 0), candidate, font=font)[2] <= max_width:
            current = candidate
        else:
            lines.append(current)
            if draw.textbbox((0, 0), word, font=font)[2] > max_width:
                overflow = True
            current = word
    lines.append(current)
    return lines, overflow


def _ellipsize(text: str, font: ImageFont.FreeTypeFont | ImageFont.ImageFont, draw: ImageDraw.ImageDraw, max_width: int) -> str:
    result = text
    while result and draw.textbbox((0, 0), result + "…", font=font)[2] > max_width:
        result = result[:-1]
    return result.rstrip() + "…" if result else "…"


def _line_height(draw: ImageDraw.ImageDraw, font: ImageFont.FreeTypeFont | ImageFont.ImageFont) -> int:
    box = draw.textbbox((0, 0), "Ag", font=font)
    return box[3] - box[1]


@lru_cache(maxsize=128)
def _font(size: int, face: str, bold: bool) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    windows_fonts = Path("C:/Windows/Fonts")
    linux_fonts = Path("/usr/share/fonts/truetype")
    if face == "serif":
        names = ("georgiab.ttf", "Georgia Bold.ttf", "DejaVuSerif-Bold.ttf", "LiberationSerif-Bold.ttf") if bold else (
            "georgia.ttf", "Georgia.ttf", "DejaVuSerif.ttf", "LiberationSerif-Regular.ttf"
        )
        paths = [windows_fonts / name for name in names[:2]] + [p for folder in (linux_fonts / "dejavu", linux_fonts / "liberation2") for p in (folder / names[2], folder / names[3])]
    else:
        names = ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf") if bold else (
            "segoeui.ttf", "arial.ttf", "DejaVuSans.ttf", "LiberationSans-Regular.ttf"
        )
        paths = [windows_fonts / name for name in names[:2]] + [p for folder in (linux_fonts / "dejavu", linux_fonts / "liberation2") for p in (folder / names[2], folder / names[3])]
    for path in paths:
        if path.exists():
            return ImageFont.truetype(str(path), size=size)
    try:
        return ImageFont.load_default(size=size)
    except TypeError:
        return ImageFont.load_default()


def _category(story: NewsStory) -> str:
    categories = {category.casefold() for article in story.articles for category in article.categories}
    if "india" in categories and "world" not in categories:
        return "INDIA BRIEFING"
    if "world" in categories:
        return "WORLD BRIEFING"
    return "NEWS BRIEFING"
