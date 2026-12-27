import contextlib
import json
import math
import re
import sys
import types
from pathlib import Path

import numpy as np
import pytest

EXAMPLES_DIR = Path(__file__).resolve().parents[1] / "examples"

DARK_THEMES = ("#212121", "#111111")
LIGHT_THEME = "#ffffff"
MIN_CONTRAST = 3.0

_NAMED_COLORS = {
    "black": "#000000",
    "white": "#ffffff",
    "red": "#ff0000",
    "green": "#008000",
    "blue": "#0000ff",
    "cyan": "#00ffff",
    "yellow": "#ffff00",
    "orange": "#ffa500",
    "purple": "#800080",
    "gray": "#808080",
    "grey": "#808080",
}


def _parse_rgb(color):
    s = color.strip().lower()
    s = _NAMED_COLORS.get(s, s)
    if re.fullmatch(r"#[0-9a-f]{3}", s):
        return tuple(int(c * 2, 16) for c in s[1:])
    if re.fullmatch(r"#[0-9a-f]{6}", s):
        return tuple(int(s[i : i + 2], 16) for i in (1, 3, 5))
    m = re.fullmatch(r"rgb\(\s*(\d+)\s*,\s*(\d+)\s*,\s*(\d+)\s*\)", s)
    if m:
        return tuple(int(v) for v in m.groups())
    return None


def _rel_luminance(rgb):
    lin = []
    for channel in rgb:
        c = channel / 255.0
        lin.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def _contrast_ratio(c1, c2):
    l1, l2 = sorted((_rel_luminance(c1), _rel_luminance(c2)), reverse=True)
    return (l1 + 0.05) / (l2 + 0.05)


@contextlib.contextmanager
def _noop_hold():
    yield


class _FakeGradient:
    pass


class _FakeCanvas:
    def __init__(self, width=700, height=500, layout=None, is_rough=False, **kwargs):
        self.width = width
        self.height = height
        self.layout = layout
        self.is_rough = is_rough
        self.fill_style = "black"
        self.stroke_style = "black"
        self.global_alpha = 1.0
        self.line_width = 1.0
        self.line_cap = "butt"
        self.line_join = "miter"
        self.font = "12px serif"
        self.text_align = "start"
        self.text_baseline = "alphabetic"
        self.rough_fill_style = "hachure"
        self.roughness = 1.0
        self.bowing = 1.0
        self._tx = 0.0
        self._ty = 0.0
        self._stack = []
        self.bg_color = None
        self.draws = []

    def save(self):
        self._stack.append(
            (self.fill_style, self.stroke_style, self.global_alpha, self._tx, self._ty)
        )

    def restore(self):
        (
            self.fill_style,
            self.stroke_style,
            self.global_alpha,
            self._tx,
            self._ty,
        ) = self._stack.pop()

    def translate(self, x, y):
        self._tx += x
        self._ty += y

    def rotate(self, angle):
        pass

    def scale(self, sx, sy=None):
        pass

    def clear(self):
        self.bg_color = None
        self.draws.clear()

    def clear_rect(self, x, y, w, h=None):
        pass

    def create_linear_gradient(self, *args, **kwargs):
        return _FakeGradient()

    def on_mouse_down(self, *args):
        pass

    def on_mouse_move(self, *args):
        pass

    def on_mouse_up(self, *args):
        pass

    def on_mouse_out(self, *args):
        pass

    def on_mouse_wheel(self, *args):
        pass

    def on_touch_start(self, *args):
        pass

    def on_touch_move(self, *args):
        pass

    def on_touch_end(self, *args):
        pass

    def on_key_down(self, *args):
        pass

    def _covers_canvas(self, x, y, w, h):
        x0 = self._tx + x
        y0 = self._ty + y
        return (
            x0 <= 0 and y0 <= 0 and (x0 + w) >= self.width and (y0 + h) >= self.height
        )

    def _record(self, op, style):
        self.draws.append((op, style, self.bg_color, self.global_alpha))

    def fill_rect(self, x, y, w, h=None):
        if h is None:
            h = w
        is_solid = (not self.is_rough) or self.rough_fill_style == "solid"
        if (
            is_solid
            and self.global_alpha == 1.0
            and isinstance(self.fill_style, str)
            and self._covers_canvas(x, y, w, h)
        ):
            self.bg_color = self.fill_style
            return
        self._record("fill_rect", self.fill_style)

    def stroke_rect(self, *args, **kwargs):
        self._record("stroke_rect", self.stroke_style)

    def fill_rects(self, *args, **kwargs):
        self._record("fill_rects", self.fill_style)

    def stroke_rects(self, *args, **kwargs):
        self._record("stroke_rects", self.stroke_style)

    def fill_circle(self, *args, **kwargs):
        self._record("fill_circle", self.fill_style)

    def stroke_circle(self, *args, **kwargs):
        self._record("stroke_circle", self.stroke_style)

    def fill_circles(self, *args, **kwargs):
        self._record("fill_circles", self.fill_style)

    def stroke_circles(self, *args, **kwargs):
        self._record("stroke_circles", self.stroke_style)

    def fill_arc(self, *args, **kwargs):
        self._record("fill_arc", self.fill_style)

    def stroke_arc(self, *args, **kwargs):
        self._record("stroke_arc", self.stroke_style)

    def stroke_line(self, *args, **kwargs):
        self._record("stroke_line", self.stroke_style)

    def stroke_lines(self, *args, **kwargs):
        self._record("stroke_lines", self.stroke_style)

    def stroke_line_segments(self, *args, **kwargs):
        self._record("stroke_line_segments", self.stroke_style)

    def fill_polygons(self, *args, **kwargs):
        self._record("fill_polygons", self.fill_style)

    def stroke_polygons(self, *args, **kwargs):
        self._record("stroke_polygons", self.stroke_style)

    def fill_text(self, *args, **kwargs):
        self._record("fill_text", self.fill_style)

    def stroke_text(self, *args, **kwargs):
        self._record("stroke_text", self.stroke_style)

    def fill_styled_rects(self, *args, **kwargs):
        pass

    def fill_styled_polygons(self, *args, **kwargs):
        pass

    def stroke_styled_line_segments(self, *args, **kwargs):
        pass


class _FakeRoughCanvas(_FakeCanvas):
    def __init__(self, width=700, height=500, layout=None, **kwargs):
        super().__init__(
            width=width, height=height, layout=layout, is_rough=True, **kwargs
        )


class _FakeMultiCanvas:
    def __init__(self, n_canvases, width=700, height=500, **kwargs):
        self.width = width
        self.height = height
        self._canvases = [
            _FakeCanvas(width=width, height=height) for _ in range(n_canvases)
        ]

    def __getitem__(self, idx):
        return self._canvases[idx]


def _load_cell_by_marker(notebook_name, marker):
    nb = json.loads((EXAMPLES_DIR / notebook_name).read_text(encoding="utf-8"))
    matches = []
    for cell in nb["cells"]:
        if cell["cell_type"] != "code":
            continue
        src = "".join(cell["source"])
        if marker(src) if callable(marker) else marker in src:
            matches.append(src)
    assert len(matches) == 1, (
        f"{notebook_name}: expected 1 code cell matching {marker!r}, "
        f"found {len(matches)}"
    )
    return matches[0]


def _exec_cell(src, namespace):
    lines = [
        line
        for line in src.splitlines()
        if "await canvas.display()" not in line
        and "await pattern_source.display()" not in line
        and not line.startswith("set_render_loop(")
    ]
    exec("\n".join(lines), namespace)


def _assert_draws_readable(canvas, label, require_transparent=False, skip_ops=()):
    assert canvas.draws, f"{label}: expected recorded draw calls"
    if require_transparent:
        assert canvas.bg_color is None, f"{label}: expected transparent canvas"
    checked = 0
    for op, style, bg, _alpha in canvas.draws:
        if op in skip_ops or isinstance(style, _FakeGradient):
            continue
        checked += 1
        fg_rgb = _parse_rgb(style)
        assert fg_rgb is not None, f"{label}: unparseable color {style!r} for {op}"
        if bg is not None:
            bg_rgb = _parse_rgb(bg)
            ratio = _contrast_ratio(fg_rgb, bg_rgb)
            assert (
                ratio >= MIN_CONTRAST
            ), f"{label}: {op} color {style} has contrast {ratio:.2f} on {bg}"
        else:
            for theme_bg in (*DARK_THEMES, LIGHT_THEME):
                ratio = _contrast_ratio(fg_rgb, _parse_rgb(theme_bg))
                assert ratio >= MIN_CONTRAST, (
                    f"{label}: {op} color {style} on transparent canvas "
                    f"has contrast {ratio:.2f} on {theme_bg}"
                )
    assert checked > 0, f"{label}: no checkable draw calls recorded"


def _stub_camera():
    class _Camera:
        def __init__(self, radius, center, aspect):
            self.radius = radius
            self.matrix = np.eye(4)

        def update_position(self, dy, dx):
            pass

    def _project_vector(x, y, z, matrix):
        return x, y, z

    return _Camera, _project_vector


def test_batch_drawing_flat_polygons_has_opaque_background_for_black_outlines():
    ns = {"np": np, "Canvas": _FakeCanvas, "hold_canvas": _noop_hold}
    src = _load_cell_by_marker(
        "07.batch_drawing.ipynb",
        "points_per_polygon=points_per_polygon",
    )
    _exec_cell(src, ns)
    _assert_draws_readable(ns["canvas"], "07.batch_drawing.ipynb[flat_polygons]")


def test_particle_system_primary_rects_stay_transparent_and_visible_on_dark_theme():
    canvas = _FakeCanvas(width=800, height=500)
    ns = {
        "canvas": canvas,
        "x": np.array([10, 20]),
        "y": np.array([30, 40]),
        "size": np.array([2, 2]),
    }
    src = _load_cell_by_marker(
        "10.particle_system.ipynb",
        lambda s: "canvas.fill_rects(x, y, size)" in s
        and "stroke_rects" not in s
        and "move_particles" not in s,
    )
    _exec_cell(src, ns)
    _assert_draws_readable(
        canvas, "10.particle_system.ipynb[primary_rects]", require_transparent=True
    )


def test_clock_background_covers_entire_canvas(monkeypatch):
    fake_ipycanvas = types.SimpleNamespace(Canvas=_FakeCanvas, hold_canvas=_noop_hold)
    monkeypatch.setitem(sys.modules, "ipycanvas", fake_ipycanvas)
    ns = {"np": np, "display": lambda *args: None}
    _exec_cell(_load_cell_by_marker("13.clock.ipynb", "def draw_clock("), ns)
    ns["draw_clock"](10, 15)
    canvas = ns["canvas"]
    assert (
        canvas.bg_color is not None
    ), "13.clock.ipynb must cover entire canvas with an opaque background"
    _assert_draws_readable(canvas, "13.clock.ipynb[draw_clock]")


@pytest.mark.parametrize(
    ("label", "marker"),
    [
        ("batch_api_circles", "# batch api circles"),
        ("batch_api_rects", "# batch api rects"),
        ("batch_api_polygons", "# batch api polygons"),
        ("batch_api_lines", "# batch api for lines"),
    ],
)
def test_offscreen_canvas_batch_cells_readable_on_dark_theme(label, marker):
    ns = {
        "Canvas": _FakeCanvas,
        "np": np,
        "pi": math.pi,
        "r": np.full(100, 10),
    }
    _exec_cell(_load_cell_by_marker("16.offscreen_canvas.ipynb", marker), ns)
    _assert_draws_readable(ns["canvas"], f"16.offscreen_canvas.ipynb[{label}]")


def test_offscreen_canvas_animation_box_visible_on_dark_theme():
    ns = {"Canvas": _FakeCanvas}
    src = _load_cell_by_marker(
        "16.offscreen_canvas.ipynb",
        "self.canvas.on_key_down(self.on_key_down)",
    )
    _exec_cell(src, ns)
    anim = ns["Animation"](ns["canvas"])
    anim(0.016)
    _assert_draws_readable(ns["canvas"], "16.offscreen_canvas.ipynb[animation_box]")


def test_plotting_background_covers_tick_margins():
    colormap = types.SimpleNamespace(scale=lambda vmin, vmax: (lambda v: "#440154"))
    branca = types.SimpleNamespace(
        colormap=types.SimpleNamespace(linear=types.SimpleNamespace(RdBu_11=colormap))
    )
    ns = {"MultiCanvas": _FakeMultiCanvas, "np": np, "branca": branca}
    _exec_cell(
        _load_cell_by_marker("17.plotting.ipynb", "class Plot(MultiCanvas):"), ns
    )
    plot = ns["Plot"](np.array([0.0, 1.0]), np.array([0.0, 1.0]))
    plot.draw_background()
    assert (
        plot[0].bg_color is not None
    ), "17.plotting.ipynb must fill the full canvas including tick margins"
    panel_fills = [
        (style, alpha)
        for op, style, _bg, alpha in plot[0].draws
        if op == "fill_rect" and style == plot.background_color
    ]
    assert panel_fills, "17.plotting.ipynb must draw the inner plot panel"
    assert all(
        alpha == 1.0 for _style, alpha in panel_fills
    ), f"17.plotting.ipynb inner plot panel must be opaque, got {panel_fills!r}"
    _assert_draws_readable(plot[0], "17.plotting.ipynb[Plot]", skip_ops=("fill_rect",))


def test_plot3d_point_cloud_visible_on_dark_theme():
    camera, project_vector = _stub_camera()
    ns = {
        "Canvas": _FakeCanvas,
        "hold_canvas": _noop_hold,
        "np": np,
        "OrbitCamera": camera,
        "project_vector": project_vector,
    }
    _exec_cell(_load_cell_by_marker("18.plot3d.ipynb", "class Plot3d(Canvas):"), ns)
    plot = ns["Plot3d"]()
    _assert_draws_readable(plot, "18.plot3d.ipynb[Plot3d]")


def test_3d_monkey_point_cloud_visible_on_dark_theme():
    camera, project_vector = _stub_camera()
    ns = {
        "Canvas": _FakeCanvas,
        "hold_canvas": _noop_hold,
        "np": np,
        "OrbitCamera": camera,
        "project_vector": project_vector,
        "vertices": np.array([[0.0, 0.0, 0.0], [1.0, 0.5, -0.5]]),
    }
    _exec_cell(
        _load_cell_by_marker("19.3d_monkey.ipynb", "class MonkeyCloud(Canvas):"), ns
    )
    cloud = ns["MonkeyCloud"]()
    _assert_draws_readable(cloud, "19.3d_monkey.ipynb[MonkeyCloud]")


def test_fractals_tree_visible_on_dark_theme():
    canvas = _FakeCanvas(width=800, height=600)
    ns = {
        "hold_canvas": _noop_hold,
        "pi": math.pi,
        "uniform": lambda a, b: (a + b) / 2.0,
    }
    _exec_cell(
        _load_cell_by_marker("21.fractals_tree.ipynb", "def recursive_draw_leaf("), ns
    )
    _exec_cell(_load_cell_by_marker("21.fractals_tree.ipynb", "def draw_tree("), ns)
    ns["draw_tree"](canvas)
    _assert_draws_readable(canvas, "21.fractals_tree.ipynb[draw_tree]")


@pytest.mark.parametrize(
    ("label", "marker", "canvas_var"),
    [
        ("shapes", "canvas.stroke_circle(300, 300, 100)", "canvas"),
        ("fill_styles", "rough_fill_style_values = [", "canvas"),
        ("stroke_styles", "canvas.line_width = 10.0", "canvas"),
        ("bowing", "canvas.bowing = i * 3.0", "canvas"),
        ("pie_chart", "c.stroke_arc(300, 300, 200, 0, 2 * pi)", "c"),
        ("particles", "canvas.fill_rects(x, y, size)", None),
    ],
)
def test_roughcanvas_examples_visible_on_dark_theme(label, marker, canvas_var):
    ns = {"RoughCanvas": _FakeRoughCanvas, "pi": math.pi, "np": np}
    if canvas_var is None:
        canvas = _FakeRoughCanvas(width=800, height=500)
        ns.update(
            canvas=canvas,
            x=np.array([10, 20]),
            y=np.array([30, 40]),
            size=np.array([5, 6]),
        )
        _exec_cell(_load_cell_by_marker("23.roughcanvas.ipynb", marker), ns)
    else:
        _exec_cell(_load_cell_by_marker("23.roughcanvas.ipynb", marker), ns)
        canvas = ns[canvas_var]
    _assert_draws_readable(canvas, f"23.roughcanvas.ipynb[{label}]")
