"""Pictures through the whole server, with MoveNet replaced by scripted body points."""
import io

import numpy as np
import pytest
from PIL import Image

from paneturner import watcher as w


def jpeg(size=(640, 480), kind="noise"):
    if kind == "black":
        image = Image.new("RGB", size)
    else:
        image = Image.fromarray(np.random.default_rng(1).integers(0, 255, (size[1], size[0], 3), "uint8"))
    b = io.BytesIO()
    image.save(b, "JPEG")
    return b.getvalue()


def points(left, right, sure=0.9):
    """Shoulders 20 % of the crop apart; left and right = how far the wrists are above them, in shoulder widths."""
    a = np.full((17, 3), 0.5, "float32")
    a[:, 2] = sure
    a[5, 1], a[6, 1] = 0.6, 0.4
    a[9, 0], a[10, 0] = 0.5 - left * 0.2, 0.5 - right * 0.2
    return a


@pytest.fixture
def clock(monkeypatch):
    now = [1000.0]
    monkeypatch.setattr(w.time, "monotonic", lambda: now[0])
    return now


def play(clock, script, step=0.1, picture=None):
    told, todo = [], iter(script)
    eye = w.Watcher(lambda rgb: next(todo), told.append)
    waits = []
    for _ in script:
        waits.append(eye.picture(picture or jpeg()))
        clock[0] += step
    return eye, told, waits


def test_one_raise_gives_one_event(clock):
    down, up = points(-1.5, -1.5), points(-1.5, 1.2)
    _, told, _ = play(clock, [down] * 12 + [up] * 3 + [points(0, 0, 0.05)] + [up] * 4 + [down] * 8)
    assert [m for m in told if m["event"] == "raise"] == [{"event": "raise", "hand": "right"}]


def test_presence_comes_goes_and_is_repeated(clock):
    nobody = points(0, 0, 0.05)
    _, told, waits = play(clock, [nobody] * 3 + [points(-1.5, -1.5)] * 5 + [nobody] * 30 + [nobody] * 330, step=1.0)
    assert [m["on"] for m in told if m["event"] == "presence"] == [False, True, False, False]
    assert waits[0] == w.IDLE and waits[5] == 0 and waits[-1] == w.IDLE


def test_black_pictures_ask_for_a_new_camera_then_stop_hammering(clock):
    _, _, waits = play(clock, [points(0, 0)] * (15 * (w.MAX_BROKEN + 2)), picture=jpeg(kind="black"))
    assert waits.count(w.BROKEN) == w.MAX_BROKEN
    assert waits[-1] == w.IDLE


def test_broken_streak_resets_after_good_picture(clock):
    told = []
    eye = w.Watcher(lambda rgb: points(-1.5, -1.5), told.append)
    black, good = jpeg(kind="black"), jpeg()
    for _ in range(15 * (w.MAX_BROKEN + 1)):
        eye.picture(black)
        clock[0] += 0.5
    assert eye.picture(good) != w.BROKEN
    assert eye.broken_streak == 0


def test_new_connection_resets_counters_and_check_away_clears_presence(clock):
    told = []
    eye = w.Watcher(lambda rgb: points(-1.5, -1.5), told.append)
    for _ in range(5):
        eye.picture(jpeg())
        clock[0] += 0.2
    assert eye.there is True
    eye.dull = 14
    eye.new_connection()
    assert eye.dull == 0 and eye.in_a_row == 0
    clock[0] += w.AWAY_AFTER + 1
    eye.check_away()
    assert eye.there is False
    assert [m["on"] for m in told if m["event"] == "presence"] == [False, True, False]


def test_pictures_are_not_kept(clock):
    eye, _, _ = play(clock, [points(-1.5, -1.5)] * 5)
    assert not any(isinstance(v, (bytes, np.ndarray, Image.Image)) for v in vars(eye).values())
    assert all(isinstance(x, (int, str)) for row in eye.numbers for x in row)


def test_only_sensible_jpegs_are_opened():
    eye = w.Watcher(None, None)
    with pytest.raises(ValueError, match="too large"):
        eye.picture(jpeg((2000, 100)))
    png = io.BytesIO()
    Image.new("RGB", (10, 10)).save(png, "PNG")
    for junk in (b"", b"not a picture", png.getvalue()):
        with pytest.raises(OSError):
            eye.picture(junk)
