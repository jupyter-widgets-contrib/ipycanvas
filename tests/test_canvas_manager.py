import importlib
import json
import sys
import types

import numpy as np
import pytest


def _import_ipycanvas():
    try:
        import ipycanvas
    except ModuleNotFoundError as exc:
        if exc.name != "ipycanvas._version":
            raise
        version_mod = types.ModuleType("ipycanvas._version")
        version_mod.__version__ = "0.0.0.test"
        sys.modules["ipycanvas._version"] = version_mod
        ipycanvas = importlib.import_module("ipycanvas")
    return ipycanvas


def _decode_command_buffer(metadata, buffers):
    raw = np.frombuffer(buffers[0], dtype=np.dtype(metadata["dtype"])).reshape(
        metadata["shape"]
    )
    return json.loads(bytes(raw).decode("utf-8"))


@pytest.fixture
def captured_manager(monkeypatch):
    _import_ipycanvas()
    from ipycanvas.canvas import _CANVAS_MANAGER

    sent = []

    def capture_send(data, buffers=None):
        sent.append(_decode_command_buffer(data, buffers or []))

    monkeypatch.setattr(_CANVAS_MANAGER, "send", capture_send)
    monkeypatch.setattr(_CANVAS_MANAGER, "_current_canvas", None)
    monkeypatch.setattr(_CANVAS_MANAGER, "_cache_initial_canvas", None)
    monkeypatch.setattr(_CANVAS_MANAGER, "_caching", False)
    monkeypatch.setattr(_CANVAS_MANAGER, "_commands_cache", [])
    monkeypatch.setattr(_CANVAS_MANAGER, "_buffers_cache", [])

    return _CANVAS_MANAGER, sent


def test_client_ready_resets_current_canvas_after_reload(captured_manager):
    ipycanvas = _import_ipycanvas()
    from ipycanvas.canvas import COMMANDS

    manager, sent = captured_manager
    canvas = ipycanvas.Canvas(width=100, height=100)

    canvas.fill_rect(10, 10, 20, 20)
    assert [cmd[0] for cmd in sent] == [COMMANDS["switchCanvas"], COMMANDS["fillRect"]]

    sent.clear()
    canvas.fill_rect(15, 15, 10, 10)
    assert [cmd[0] for cmd in sent] == [COMMANDS["fillRect"]]

    # Simulate browser reload: newly created CanvasManagerModel sends client_ready
    manager._handle_msg(
        {
            "content": {
                "data": {"method": "custom", "content": {"event": "client_ready"}}
            },
            "buffers": [],
        }
    )
    assert manager._current_canvas is None

    sent.clear()
    canvas.fill_rect(10, 10, 20, 20)
    assert [cmd[0] for cmd in sent] == [COMMANDS["switchCanvas"], COMMANDS["fillRect"]]


def test_client_ready_during_hold_canvas_prepends_switch_canvas(captured_manager):
    ipycanvas = _import_ipycanvas()
    from ipywidgets import widget_serialization

    from ipycanvas.canvas import COMMANDS

    manager, sent = captured_manager
    canvas = ipycanvas.Canvas(width=100, height=100)

    canvas.fill_rect(0, 0, 10, 10)
    sent.clear()

    with ipycanvas.hold_canvas():
        canvas.fill_rect(10, 10, 20, 20)
        manager._handle_msg(
            {
                "content": {
                    "data": {"method": "custom", "content": {"event": "client_ready"}}
                },
                "buffers": [],
            }
        )

    assert len(sent) == 1
    assert [cmd[0] for cmd in sent[0]] == [
        COMMANDS["switchCanvas"],
        COMMANDS["fillRect"],
    ]
    assert sent[0][0] == [
        COMMANDS["switchCanvas"],
        [widget_serialization["to_json"](canvas, None)],
    ]


def test_client_ready_during_multicanvas_hold_canvas_prepends_initial_canvas(
    captured_manager,
):
    ipycanvas = _import_ipycanvas()
    from ipywidgets import widget_serialization

    from ipycanvas.canvas import COMMANDS

    manager, sent = captured_manager
    c1 = ipycanvas.Canvas(width=100, height=100)
    c2 = ipycanvas.Canvas(width=100, height=100)

    c1.fill_rect(0, 0, 10, 10)
    sent.clear()

    with ipycanvas.hold_canvas():
        c1.fill_rect(10, 10, 20, 20)
        c2.fill_rect(30, 30, 40, 40)
        manager._handle_msg(
            {
                "content": {
                    "data": {"method": "custom", "content": {"event": "client_ready"}}
                },
                "buffers": [],
            }
        )

    assert len(sent) == 1
    assert [cmd[0] for cmd in sent[0]] == [
        COMMANDS["switchCanvas"],
        COMMANDS["fillRect"],
        COMMANDS["switchCanvas"],
        COMMANDS["fillRect"],
    ]
    assert sent[0][0] == [
        COMMANDS["switchCanvas"],
        [widget_serialization["to_json"](c1, None)],
    ]
    assert sent[0][1][1] == [10, 10, 20, 20]
    assert sent[0][2] == [
        COMMANDS["switchCanvas"],
        [widget_serialization["to_json"](c2, None)],
    ]
    assert sent[0][3][1] == [30, 30, 40, 40]
