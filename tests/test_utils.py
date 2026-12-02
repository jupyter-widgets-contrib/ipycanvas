import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest


def _load_utils(monkeypatch=None, hide_orjson=False):
    utils_path = Path(__file__).resolve().parents[1] / "ipycanvas" / "utils.py"
    if hide_orjson and monkeypatch is not None:
        monkeypatch.setitem(sys.modules, "orjson", None)
    spec = importlib.util.spec_from_file_location(
        "ipycanvas_utils_under_test", utils_path
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _decode_commands(metadata, buffer):
    raw = np.frombuffer(buffer, dtype=np.dtype(metadata["dtype"])).reshape(
        metadata["shape"]
    )
    return json.loads(bytes(raw).decode("utf-8"))


def test_commands_to_buffer_without_orjson_serializes_numpy_types(monkeypatch):
    utils = _load_utils(monkeypatch=monkeypatch, hide_orjson=True)
    assert utils.ORJSON_AVAILABLE is False

    commands = [
        [0, [np.int64(10), np.int32(20), np.uint8(30), np.float32(1.5)], 0],
        [1, [np.float16(2.5), np.float64(3.25), np.bool_(True)], 0],
        [2, [np.array([1, 2], dtype=np.int64)], 0],
    ]

    metadata, buffer = utils.commands_to_buffer(commands)
    decoded = _decode_commands(metadata, buffer)
    assert decoded == [
        [0, [10, 20, 30, 1.5], 0],
        [1, [2.5, 3.25, True], 0],
        [2, [[1, 2]], 0],
    ]


def test_commands_to_buffer_when_orjson_flag_disabled(monkeypatch):
    utils = _load_utils()
    monkeypatch.setattr(utils, "ORJSON_AVAILABLE", False)

    commands = [[5, [np.int64(42), np.bool_(False)], 0]]
    metadata, buffer = utils.commands_to_buffer(commands)
    assert _decode_commands(metadata, buffer) == [[5, [42, False], 0]]


def test_commands_to_buffer_without_orjson_rejects_unknown_type(monkeypatch):
    utils = _load_utils(monkeypatch=monkeypatch, hide_orjson=True)

    with pytest.raises(TypeError):
        utils.commands_to_buffer([[0, [object()], 0]])
