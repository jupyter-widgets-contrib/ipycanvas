import pytest

from ipycanvas import Canvas, hold_canvas


def test_hold_canvas_stops_caching_after_exception(monkeypatch):
    canvas = Canvas()
    sent = []
    monkeypatch.setattr(
        canvas._canvas_manager, "send", lambda *args, **kwargs: sent.append(args)
    )

    with pytest.raises(ValueError):
        with hold_canvas():
            canvas.fill_rect(0, 0, 10)
            raise ValueError("error in drawing code")

    # The commands issued before the error are sent
    assert len(sent) == 1

    canvas.fill_rect(20, 20, 10)

    assert len(sent) == 2
