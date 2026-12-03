"""앱 아이콘 한 벌. 트레이·exe·설치기가 모두 여기서 나온다. (plan-deploy.md D5)

그림으로 그려 두면 저장소에 바이너리를 넣지 않아도 되고, 트레이와 exe 아이콘이 어긋나지 않는다.
"""

from pathlib import Path

from PIL import Image, ImageChops, ImageDraw

ICO_SIZES = (16, 24, 32, 48, 64, 128, 256)
FIELD_COLOR = (6, 24, 32, 255)
RING_COLOR = (0, 183, 253, 255)
MARK_COLOR = (220, 244, 255, 255)

_CHEVRON = [(0.5, 0.045), (0.622, 0.375), (0.562, 0.375), (0.5, 0.20), (0.438, 0.375), (0.378, 0.375)]
_STRIPE_ROWS = ((0.355, 0.398), (0.418, 0.461), (0.481, 0.524))
_LEGS = (
    [(0.345, 0.50), (0.425, 0.50), (0.295, 0.93), (0.175, 0.93)],
    [(0.655, 0.50), (0.575, 0.50), (0.705, 0.93), (0.825, 0.93)],
)
_GAPS = (
    [(0.452, 0.345), (0.548, 0.345), (0.568, 0.405), (0.432, 0.405)],
    [(0.428, 0.470), (0.572, 0.470), (0.590, 0.535), (0.410, 0.535)],
)
_PLAY = [(0.44, 0.625), (0.585, 0.715), (0.44, 0.805)]


def _scaled(points: list[tuple[float, float]], big: int) -> list[tuple[float, float]]:
    return [(x * big, y * big) for x, y in points]


def _disc(draw: ImageDraw.ImageDraw, big: int, inset: float, fill) -> None:
    draw.ellipse((inset * big, inset * big, (1 - inset) * big, (1 - inset) * big), fill=fill)


def app_icon_image(size: int = 256) -> Image.Image:
    """아글라이아 문양(고리·별·가로 줄무늬)을 본떠 다시 그리고, 글자 자리에 재생 삼각형을 넣는다."""
    scale = 8 if size < 64 else 4
    big = size * scale
    img = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    _disc(draw, big, 0.02, FIELD_COLOR)
    _disc(draw, big, 0.045, RING_COLOR)
    _disc(draw, big, 0.10, FIELD_COLOR)

    star = Image.new("L", (big, big), 0)
    star_draw = ImageDraw.Draw(star)
    star_draw.polygon(_scaled(_CHEVRON, big), fill=255)
    for row, (top, bottom) in enumerate(_STRIPE_ROWS):
        left = 0.105 + 0.042 * row
        stripe = [(left, top), (1 - left, top), (1 - left - 0.032, bottom), (left + 0.032, bottom)]
        star_draw.polygon(_scaled(stripe, big), fill=255)
    for leg in _LEGS:
        star_draw.polygon(_scaled(leg, big), fill=255)
    for gap in _GAPS:
        star_draw.polygon(_scaled(gap, big), fill=0)
    inside = Image.new("L", (big, big), 0)
    _disc(ImageDraw.Draw(inside), big, 0.075, 255)
    img.paste(Image.new("RGBA", (big, big), RING_COLOR), (0, 0), ImageChops.multiply(star, inside))

    ImageDraw.Draw(img).polygon(_scaled(_PLAY, big), fill=MARK_COLOR)
    return img.resize((size, size), Image.LANCZOS)


def save_ico(path: Path, sizes: tuple[int, ...] = ICO_SIZES) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    largest = app_icon_image(max(sizes))
    largest.save(path, format="ICO", sizes=[(s, s) for s in sizes])
    return path
