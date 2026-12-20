"""Pose coordinate conversions, adaptive cropping and 192 x 192 sampling."""
import numpy as np

from paneturner import pose
from paneturner.rules import LOST


def _raw(ls=(0.5, 0.6), rs=(0.5, 0.4), lw=(0.5, 0.7), rw=(0.5, 0.3), score=0.9):
    a = np.full((17, 3), 0.5, "float32")
    a[:, 2] = score
    a[pose.LEFT_SHOULDER, :2] = ls
    a[pose.RIGHT_SHOULDER, :2] = rs
    a[pose.LEFT_WRIST, :2] = lw
    a[pose.RIGHT_WRIST, :2] = rw
    return a


def test_up_and_side_are_invariant_to_horizontal_mirroring():
    crop = (0.0, 0.0, 100.0)
    normal = pose.Pose(_raw(ls=(0.5, 0.6), rs=(0.5, 0.4), rw=(0.3, 0.7)), 100, 100, crop)
    mirrored = pose.Pose(_raw(ls=(0.5, 0.4), rs=(0.5, 0.6), rw=(0.3, 0.3)), 100, 100, crop)
    assert normal.width() == mirrored.width() == 20
    assert normal.up(pose.RIGHT_WRIST) == mirrored.up(pose.RIGHT_WRIST) == 100
    assert normal.side(pose.RIGHT_WRIST) == mirrored.side(pose.RIGHT_WRIST) == 100


def test_missing_shoulders_or_wrist_reports_lost():
    raw = _raw()
    raw[pose.LEFT_WRIST, 2] = 0.1
    p = pose.Pose(raw, 100, 100, (0.0, 0.0, 100.0))
    assert p.up(pose.LEFT_WRIST) == LOST
    assert p.side(pose.LEFT_WRIST) == LOST

    raw[:, 2] = 0.1
    nobody = pose.Pose(raw, 100, 100, (0.0, 0.0, 100.0))
    assert nobody.width() == -100
    assert pose.next_crop(nobody, (0.0, 0.0, 50.0)) is None


def test_next_crop_zooms_and_smooths():
    p = pose.Pose(_raw(ls=(0.5, 0.55), rs=(0.5, 0.45), lw=(0.5, 0.55), rw=(0.5, 0.45)), 480, 640, (0.0, 0.0, 640.0))
    first = pose.next_crop(p, None)
    assert first is not None and first[2] < 640.0
    second = pose.next_crop(p, (0.0, 0.0, 640.0))
    assert second == tuple((a + b) / 2 for a, b in zip((0.0, 0.0, 640.0), first))


def test_sample_pads_out_of_bounds_with_black():
    pic = np.full((40, 20, 3), 200, "uint8")
    out = pose.sample(pic, pose.whole_picture(20, 40))
    assert out.shape == (pose.SIZE, pose.SIZE, 3)
    assert (out[:, 0] == 0).all() and (out[:, -1] == 0).all()
    assert (out[:, pose.SIZE // 2] == 200).all()
