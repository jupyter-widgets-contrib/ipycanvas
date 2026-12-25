import pytest

from ipycanvas import MultiCanvas, MultiRoughCanvas

EVENTS = [
    ("client_ready", {}, ()),
    *[
        (name, {"x": 12, "y": 34}, (12, 34))
        for name in (
            "mouse_move",
            "mouse_down",
            "mouse_up",
            "mouse_out",
            "mouse_wheel",
        )
    ],
    *[
        (
            name,
            {"touches": [{"x": 12, "y": 34}, {"x": 56, "y": 78}]},
            ([(12, 34), (56, 78)],),
        )
        for name in ("touch_start", "touch_end", "touch_move", "touch_cancel")
    ],
    (
        "key_down",
        {"key": "a", "shift_key": True, "ctrl_key": False, "meta_key": True},
        ("a", True, False, True),
    ),
]


@pytest.mark.parametrize("canvas_type", [MultiCanvas, MultiRoughCanvas])
@pytest.mark.parametrize("event, payload, expected", EVENTS)
def test_multicanvas_frontend_callbacks(canvas_type, event, payload, expected):
    canvas = canvas_type(2)
    received = []
    first_layer = []

    def callback(*args):
        received.append(args)

    def first_layer_callback(*args):
        first_layer.append(args)

    try:
        register = getattr(canvas, f"on_{event}")
        register(callback)
        getattr(canvas[0], f"on_{event}")(first_layer_callback)
        canvas._handle_custom_msg({"event": event, **payload}, [])
        assert received == [expected]
        assert first_layer == []

        register(callback, remove=True)
        canvas._handle_custom_msg({"event": event, **payload}, [])
        assert received == [expected]
        assert first_layer == []
    finally:
        canvas.close()


@pytest.mark.parametrize("n_canvases", [0, -1])
def test_multiroughcanvas_without_layers(n_canvases):
    canvas = MultiRoughCanvas(n_canvases)
    try:
        assert len(canvas._canvases) == 0
    finally:
        canvas.close()
