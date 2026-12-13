"""Original diagrams for an allowlist of exact 0010 release question stems."""

import io
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from functools import cache
from html import escape
from math import atan2, cos, degrees, dist, radians, sin
from typing import Protocol

from PIL import Image, ImageDraw, ImageFont

from app.practice_v0011 import examples

WIDTH, HEIGHT = 440, 285
INK = "#172c40"
BLUE = "#175ca1"
ORANGE = "#a04412"
GRID = "#dce4eb"
PALE = "#a8cdeb"
Point = tuple[float, float]


class Canvas(Protocol):
    def line(self, points: Sequence[Point], color: str = INK, width: int = 2) -> None: ...

    def polygon(self, points: Sequence[Point], fill: str, color: str = INK) -> None: ...

    def circle(self, center: Point, radius: float, fill: str, color: str = INK) -> None: ...

    def label(self, point: Point, text: str, color: str = INK) -> None: ...


class SvgCanvas:
    def __init__(self) -> None:
        self.elements: list[str] = []

    @staticmethod
    def _points(points: Sequence[Point]) -> str:
        return " ".join(f"{x:.3f},{y:.3f}" for x, y in points)

    def line(self, points: Sequence[Point], color: str = INK, width: int = 2) -> None:
        self.elements.append(
            f'<polyline points="{self._points(points)}" fill="none" '
            f'stroke="{color}" stroke-width="{width}"/>'
        )

    def polygon(self, points: Sequence[Point], fill: str, color: str = INK) -> None:
        self.elements.append(
            f'<polygon points="{self._points(points)}" fill="{fill}" stroke="{color}"/>'
        )

    def circle(self, center: Point, radius: float, fill: str, color: str = INK) -> None:
        x, y = center
        self.elements.append(f'<circle cx="{x:g}" cy="{y:g}" r="{radius:g}" '
                             f'fill="{fill}" stroke="{color}"/>')

    def label(self, point: Point, text: str, color: str = INK) -> None:
        x, y = point
        self.elements.append(f'<text x="{x:g}" y="{y:g}" fill="{color}">{escape(text)}</text>')

    def render(self, caption: str) -> str:
        return (
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH}" height="{HEIGHT}" '
            f'viewBox="0 0 {WIDTH} {HEIGHT}" role="img" aria-labelledby="title">'
            f'<title id="title">{escape(caption)}</title>'
            '<rect width="100%" height="100%" fill="white"/>'
            '<g font-family="sans-serif" font-size="14" text-anchor="middle" '
            'dominant-baseline="central" stroke-linejoin="round" stroke-linecap="round">'
            f'{"".join(self.elements)}</g></svg>'
        )


class PngCanvas:
    scale = 2

    def __init__(self) -> None:
        self.image = Image.new("RGB", (WIDTH * self.scale, HEIGHT * self.scale), "white")
        self.draw = ImageDraw.Draw(self.image)
        self.font = ImageFont.load_default()

    def _point(self, point: Point) -> tuple[int, int]:
        return round(point[0] * self.scale), round(point[1] * self.scale)

    def line(self, points: Sequence[Point], color: str = INK, width: int = 2) -> None:
        self.draw.line([self._point(p) for p in points], fill=color, width=width * self.scale)

    def polygon(self, points: Sequence[Point], fill: str, color: str = INK) -> None:
        self.draw.polygon([self._point(p) for p in points], fill=fill, outline=color, width=self.scale)

    def circle(self, center: Point, radius: float, fill: str, color: str = INK) -> None:
        x, y = center
        self.draw.ellipse(
            [self._point((x - radius, y - radius)), self._point((x + radius, y + radius))],
            fill=fill, outline=color, width=self.scale,
        )

    def label(self, point: Point, text: str, color: str = INK) -> None:
        left, top, right, bottom = self.font.getbbox(text)
        # Scale Pillow's bundled font without requiring any system font or FreeType.
        mask = Image.new("L", (right - left, bottom - top))
        ImageDraw.Draw(mask).text((-left, -top), text, fill=255, font=self.font)
        mask = mask.resize((mask.width * self.scale, mask.height * self.scale), Image.Resampling.LANCZOS)
        x, y = self._point(point)
        self.image.paste(color, (x - mask.width // 2, y - mask.height // 2,
                                 x + (mask.width + 1) // 2, y + (mask.height + 1) // 2), mask)

    def render(self) -> bytes:
        buffer = io.BytesIO()
        self.image.save(buffer, format="PNG")
        return buffer.getvalue()


def _right_triangle(canvas: Canvas) -> None:
    a, b, c = (96, 55), (336, 235), (96, 235)
    canvas.line((a, b, c, a))
    canvas.line(((96, 220), (111, 220), (111, 235)), BLUE)
    for point, text in (
        ((85, 42), "A"), ((352, 242), "B"), ((84, 247), "C"),
        ((69, 145), "6 cm"), ((216, 252), "8 cm"), ((237, 132), "10 cm"),
    ):
        canvas.label(point, text)


def _arc(center: Point, radius: float, start: float, end: float) -> list[Point]:
    x, y = center
    count = max(2, round(abs(end - start) / 2))
    angles = (radians(start + (end - start) * i / count) for i in range(count + 1))
    return [(x + radius * cos(angle), y + radius * sin(angle)) for angle in angles]


def _triangle_lines(canvas: Canvas) -> None:
    a, b, c = (134, 46), (51, 231), (384, 231)
    d = (a[0], b[1])
    e = ((b[0] + c[0]) / 2, b[1])
    ab, ac = dist(a, b), dist(a, c)
    f = ((ac * b[0] + ab * c[0]) / (ab + ac), b[1])
    canvas.line((a, b, c, a))
    for point in (d, e, f):
        canvas.line((a, point), BLUE)
    canvas.line(((134, 217), (120, 217), (120, 231)), BLUE)
    for x in ((b[0] + e[0]) / 2, (e[0] + c[0]) / 2):
        canvas.line(((x - 3, 226), (x + 3, 236)))
    ray_c, ray_f, ray_b = (degrees(atan2(y - a[1], x - a[0])) for x, y in (c, f, b))
    for start, end in ((ray_c + 3, ray_f - 3), (ray_f + 3, ray_b - 3)):
        canvas.line(_arc(a, 35, start, end), BLUE, 1)
    for (x, y), name in zip((a, b, d, f, e, c), "ABDFEC", strict=True):
        canvas.label((x, y - 14 if name == "A" else y + 17), name)


def _midline(canvas: Canvas) -> None:
    a, b, c = (132, 49), (56, 229), (312, 229)
    d, e, f = (94, 139), (222, 139), (350, 139)
    canvas.line((a, b, c, a))
    canvas.line((c, f), BLUE, 1)
    canvas.line((d, f), BLUE)
    for point in (d, e, f):
        canvas.circle(point, 2.5, BLUE, BLUE)
    for point, name in (
        ((131, 33), "A"), ((46, 245), "B"), ((313, 246), "C"),
        ((80, 133), "D"), ((232, 126), "E"), ((364, 133), "F"),
    ):
        canvas.label(point, name)


@dataclass(frozen=True)
class Plot:
    x_min: float
    x_max: float
    y_min: float
    y_max: float

    def point(self, x: float, y: float) -> Point:
        return (55 + 325 * (x - self.x_min) / (self.x_max - self.x_min),
                231 - 189 * (y - self.y_min) / (self.y_max - self.y_min))

    def axes(
        self, canvas: Canvas, x_ticks: Sequence[float], y_ticks: Sequence[float],
        x_label: str, y_label: str,
    ) -> None:
        left, right = 55, 380
        top, bottom = 42, 231
        zero_x = max(self.x_min, 0)
        zero_y = max(self.y_min, 0)
        axis_x, axis_y = self.point(zero_x, zero_y)
        for x in x_ticks:
            px, _ = self.point(x, zero_y)
            canvas.line(((px, top), (px, bottom)), GRID, 1)
            canvas.label((px - 8 if x == 0 and zero_x == 0 and zero_y == 0 else px, axis_y + 15), f"{x:g}")
        for y in y_ticks:
            _, py = self.point(zero_x, y)
            canvas.line(((left, py), (right, py)), GRID, 1)
            if y != 0:
                canvas.label((axis_x - 16, py), f"{y:g}")
        canvas.line(((left, axis_y), (right + 6, axis_y)))
        canvas.line(((axis_x, bottom), (axis_x, top - 6)))
        canvas.polygon(((right + 9, axis_y), (right + 2, axis_y - 3), (right + 2, axis_y + 3)), INK)
        canvas.polygon(((axis_x, top - 9), (axis_x - 3, top - 2), (axis_x + 3, top - 2)), INK)
        canvas.label((414, axis_y), x_label)
        canvas.label((axis_x, top - 23), y_label)

    def connect(self, canvas: Canvas, points: Sequence[Point], color: str = BLUE) -> None:
        canvas.line([self.point(x, y) for x, y in points], color, 3)

    def mark(self, canvas: Canvas, points: Sequence[Point]) -> None:
        for x, y in points:
            canvas.circle(self.point(x, y), 3.5, BLUE, BLUE)


def _distance(canvas: Canvas) -> None:
    plot = Plot(0, 11, 0, 360)
    plot.axes(canvas, (0, 4, 7, 11), (0, 80, 160, 240, 320), "t (min)", "s (m)")
    points = ((0, 0), (4, 320), (7, 320), (11, 80))
    plot.connect(canvas, points)
    plot.mark(canvas, points)


def _parabola(canvas: Canvas) -> None:
    plot = Plot(-6, 4, -11, 20)
    plot.axes(canvas, (-4, 0, 2), (), "x", "y")
    xs = (i / 12 for i in range(-72, 49))
    plot.connect(canvas, [(x, (x + 4) * (x - 2)) for x in xs])
    plot.mark(canvas, ((-4, 0), (2, 0)))


def _reciprocal_and_line(canvas: Canvas) -> None:
    plot = Plot(0, 8, 0, 8)
    plot.axes(canvas, (0, 2, 4, 6, 8), (0, 2, 4, 6, 8), "x", "y")
    xs = (i / 20 for i in range(20, 161))
    plot.connect(canvas, [(x, 8 / x) for x in xs])
    plot.connect(canvas, ((0, 2), (6, 8)), ORANGE)
    plot.mark(canvas, ((2, 4),))
    canvas.label(plot.point(2.85, 4.15), "(2, 4)")
    canvas.label(plot.point(6.6, 1.8), "y = 8/x", BLUE)
    canvas.label(plot.point(6.45, 6.6), "y = x + 2", ORANGE)


def _temperature(canvas: Canvas) -> None:
    plot = Plot(8, 12, 12, 26)
    plot.axes(canvas, (8, 9, 10, 11, 12), (12, 14, 16, 18, 20, 22, 24, 26), "t (h)", "T (°C)")
    points = ((8, 16), (9, 19), (10, 23), (11, 22), (12, 24))
    plot.connect(canvas, points)
    plot.mark(canvas, points)


def _histogram(canvas: Canvas) -> None:
    plot = Plot(0, 30, 0, 11)
    plot.axes(canvas, (0, 10, 20, 30), (0, 2, 4, 6, 8, 10), "t (min)", "n")
    for lower, height in ((0, 4), (10, 10), (20, 6)):
        corners = ((lower, 0), (lower, height), (lower + 10, height), (lower + 10, 0))
        canvas.polygon([plot.point(x, y) for x, y in corners], PALE, BLUE)
        canvas.label(plot.point(lower + 5, height - 0.8), str(height))


def _pie(canvas: Canvas) -> None:
    center, radius = (220, 143), 102
    canvas.circle(center, radius, "#e8eef5")
    sector = _arc(center, radius, -90, -90 + 360 * 42 / 120)
    canvas.polygon([center, *sector], PALE)
    canvas.circle(center, 2.5, INK)
    canvas.label((268, 117), "42")
    canvas.label((169, 170), "120 - 42")


@dataclass(frozen=True)
class Diagram:
    caption: str
    draw: Callable[[Canvas], None]


_DIAGRAMS = {
    "CN-M7B-01-01-04": Diagram("直角三角形 ABC 与三边长度", _right_triangle),
    "CN-M8A-01-01-04": Diagram("三角形 ABC 中从 A 引出的三条线段", _triangle_lines),
    "CN-M8B-03-02-01": Diagram("三角形 ABC、边的中点 D、E 及延长点 F", _midline),
    "CN-M8B-04-01-07": Diagram("离校门的距离 s（米）随时间 t（分钟）的变化", _distance),
    "CN-M9A-02-03-04": Diagram("开口向上的抛物线与横轴的两个交点", _parabola),
    "CN-M9B-01-02-07": Diagram("双曲线的第一象限分支与直线的交点", _reciprocal_and_line),
    "CN-M7B-06-02-02": Diagram("温室整点气温 T（摄氏度）的折线统计图", _temperature),
    "CN-M8B-05-01-03": Diagram("到校时间 t（分钟）与各组频数 n 的直方图", _histogram),
    "CN-M7B-06-02-03": Diagram("书法类别（蓝色）与其余答卷的比例", _pie),
}


@cache
def _codes_by_stem() -> dict[str, str]:
    return {examples(code[4:6])[code]["stem"]: code for code in _DIAGRAMS}


def diagram_code(stem: str) -> str | None:
    """Look up the exact release text, including when supplied as a frozen paper stem."""
    return _codes_by_stem().get(stem)


def diagram_url(stem: str) -> str | None:
    code = diagram_code(stem)
    return f"/api/v1/public/diagrams/{code}.svg" if code else None


def diagram_caption(code: str) -> str:
    return _DIAGRAMS[code].caption


def diagram_svg(code: str) -> str | None:
    if code not in _DIAGRAMS:
        return None
    return _render_svg(code)


@cache
def _render_svg(code: str) -> str:
    diagram = _DIAGRAMS[code]
    canvas = SvgCanvas()
    diagram.draw(canvas)
    return canvas.render(diagram.caption)


@cache
def diagram_png(code: str) -> bytes:
    canvas = PngCanvas()
    _DIAGRAMS[code].draw(canvas)
    return canvas.render()
