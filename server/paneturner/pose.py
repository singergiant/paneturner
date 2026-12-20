"""From a picture to a few body numbers, with Google's MoveNet Lightning.

The way the picture is cropped around the person and sampled follows PoseLogic in Lemon Glass Panes
(MIT, (c) 2026 git-nimrod and contributors).
"""
import numpy as np

from .rules import LOST

SIZE = 192                      # MoveNet Lightning looks at 192 x 192 pixels
SURE = 0.3                      # points with a lower score count as not seen
LEFT_SHOULDER, RIGHT_SHOULDER, LEFT_WRIST, RIGHT_WRIST = 5, 6, 9, 10


class Model:
    def __init__(self, path):
        from ai_edge_litert.interpreter import Interpreter
        self.net = Interpreter(path, num_threads=1)
        self.net.allocate_tensors()
        self.input = self.net.get_input_details()[0]
        self.output = self.net.get_output_details()[0]["index"]

    def __call__(self, rgb):
        self.net.set_tensor(self.input["index"], rgb[None].astype(self.input["dtype"]))
        self.net.invoke()
        return self.net.get_tensor(self.output)[0, 0].copy()


class Pose:
    """MoveNet's 17 points, placed back in the upright picture."""

    def __init__(self, raw, width, height, crop):
        left, top, side = crop
        self.v = top + raw[:, 0] * side
        self.u = left + raw[:, 1] * side
        self.score = raw[:, 2]
        self.pic_w, self.pic_h = width, height

    def sees(self, i):
        return self.score[i] >= SURE

    def shoulders(self):
        return self.sees(LEFT_SHOULDER) and self.sees(RIGHT_SHOULDER)

    def shoulder_px(self):
        return abs(float(self.u[LEFT_SHOULDER] - self.u[RIGHT_SHOULDER]))

    def width(self):
        """Shoulder width in % of the picture, or -100 without shoulders."""
        return round(self.shoulder_px() / self.pic_w * 100) if self.shoulders() else -100

    def up(self, wrist):
        if not (self.shoulders() and self.sees(wrist)):
            return LOST
        top = min(self.v[LEFT_SHOULDER], self.v[RIGHT_SHOULDER])
        return round((top - self.v[wrist]) / max(20.0, self.shoulder_px()) * 100)

    def side(self, wrist):
        if not (self.shoulders() and self.sees(wrist)):
            return LOST
        middle = (self.u[LEFT_SHOULDER] + self.u[RIGHT_SHOULDER]) / 2
        towards_left = 1 if self.u[LEFT_SHOULDER] >= self.u[RIGHT_SHOULDER] else -1
        return round((self.u[wrist] - middle) * towards_left / max(20.0, self.shoulder_px()) * 100)


def whole_picture(width, height):
    side = float(max(width, height))
    return (width - side) / 2, (height - side) / 2, side


def next_crop(pose, previous):
    """Look closer around the person next time; None = the whole picture."""
    if not pose.shoulders():
        return None
    full = float(max(pose.pic_w, pose.pic_h))
    w = max(8.0, pose.shoulder_px())
    seen = pose.score >= SURE
    side = max(w * 6.2, 1.25 * max(np.ptp(pose.u[seen]), np.ptp(pose.v[seen])), full * 0.2)
    if side >= full * 0.95:
        return None
    crop = ((pose.u[LEFT_SHOULDER] + pose.u[RIGHT_SHOULDER]) / 2 - side / 2,
            (pose.v[LEFT_SHOULDER] + pose.v[RIGHT_SHOULDER]) / 2 + w * 0.4 - side / 2,
            side)
    return crop if previous is None else tuple((a + b) / 2 for a, b in zip(previous, crop))


def sample(picture, crop):
    """The square crop of an upright RGB picture at 192 x 192, black outside the picture."""
    left, top, side = crop
    step = side / SIZE
    h, w = picture.shape[:2]
    us = np.floor(left + (np.arange(SIZE) + 0.5) * step).astype(int)
    vs = np.floor(top + (np.arange(SIZE) + 0.5) * step).astype(int)
    out = picture[np.clip(vs, 0, h - 1)[:, None], np.clip(us, 0, w - 1)[None, :]].copy()
    out[(vs < 0) | (vs >= h)] = 0
    out[:, (us < 0) | (us >= w)] = 0
    return out
