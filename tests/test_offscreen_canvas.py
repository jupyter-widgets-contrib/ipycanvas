import sys
from unittest.mock import MagicMock

import numpy as np
import pytest


@pytest.fixture
def pyjs(monkeypatch):
    """Stand in for pyjs, which only exists in the browser."""
    fake = MagicMock()
    # Keep the float32 batch buffers readable, mock the image buffers
    fake.buffer_to_js_typed_array.side_effect = lambda buffer, view: (
        buffer if buffer.dtype == np.float32 else MagicMock()
    )
    monkeypatch.setitem(sys.modules, "pyjs", fake)
    yield fake
    for name in list(sys.modules):
        if name.startswith("ipycanvas.offscreen_canvas"):
            del sys.modules[name]


@pytest.fixture
def canvas(pyjs):
    from ipycanvas.offscreen_canvas import OffscreenCanvas

    canvas = OffscreenCanvas(width=200, height=100)
    canvas._ctx = MagicMock()
    return canvas


def test_clear_rect(canvas):
    canvas.clear_rect(1, 2, 3, 4)
    canvas._ctx.clearRect.assert_called_with(1, 2, 3, 4)

    canvas.clear_rect(1, 2, 3)
    canvas._ctx.clearRect.assert_called_with(1, 2, 3, 3)


def test_stroke_styled_polygons_sends_points(canvas):
    triangle = np.array([[0, 0], [10, 0], [5, 8]])

    canvas.stroke_styled_polygons([triangle], color=[[255, 0, 0]])

    n_polygons, points, points_per_polygon, color, alpha, sizes = (
        canvas._ctx.strokeStyledPolygons.call_args.args
    )
    assert n_polygons == 1
    np.testing.assert_array_equal(points[: int(sizes[0])], triangle.ravel())


@pytest.mark.parametrize("channels", [(), (1,), (3,), (4,)])
def test_put_image_data_sends_rgba_pixels(canvas, pyjs, channels):
    image = np.full((2, 5) + channels, 255, dtype=np.uint8)
    canvas.put_image_data(image, 7, 9)

    pixels = pyjs.buffer_to_js_typed_array.call_args.args[0]
    np.testing.assert_array_equal(pixels, np.full(2 * 5 * 4, 255))
    _, width, height, _ = pyjs.js.ImageData.new.call_args.args
    assert (width, height) == (5, 2)
