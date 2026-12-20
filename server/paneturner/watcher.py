"""Everything that is remembered between pictures. The pictures themselves are not."""
import collections
import io
import time

import numpy as np
from PIL import Image

from . import pose
from .rules import RaiseRule, SwipeRule

AWAY_AFTER = 20.0       # seconds without a person before "nobody is there"
REPEAT = 300.0          # say again who is there this often, in case Home Assistant was restarted
IDLE = 400              # ms between pictures while nobody is there
BROKEN = -1             # answer: this picture is broken, open the camera again
MAX_BROKEN = 3          # stop reopening the camera after this many blank streaks (e.g. a pitch-black room)
LARGEST_SIDE = 1920


class Watcher:
    def __init__(self, model, tell, rotate=270):
        self.model, self.tell = model, tell
        self.turns = {0: 0, 90: -1, 180: 2, 270: 1}[rotate]
        self.there = None
        self.told = self.seen = self.noted = -1e9
        self.in_a_row = self.dull = self.broken_streak = 0
        self.count, self.busy = 0, 0.0
        self.numbers = collections.deque(maxlen=12000)      # about 20 minutes, body numbers only
        self.new_connection()

    def new_connection(self):
        self.raise_rule, self.swipe_rule = RaiseRule(), SwipeRule()
        self.crop = None
        self.in_a_row = self.dull = self.broken_streak = 0

    def check_away(self, t=None):
        """Clear presence when the mirror stays disconnected past AWAY_AFTER."""
        t = time.monotonic() if t is None else t
        if self.there and t - self.seen >= AWAY_AFTER:
            self.there, self.told = False, t
            self.tell({"event": "presence", "on": False})

    def picture(self, jpeg):
        """One picture in, milliseconds to wait before the next one out (or BROKEN)."""
        t = time.monotonic()
        image = self._open(jpeg)
        if image[::8, ::8].std() < 0.5:
            self.dull += 1
        else:
            self.dull = self.broken_streak = 0
        if self.dull >= 15:
            self.dull = 0
            self._presence(-100, t)
            if self.broken_streak < MAX_BROKEN:
                self.broken_streak += 1
                return BROKEN
            return IDLE
        h, w = image.shape[:2]
        crop = self.crop or pose.whole_picture(w, h)
        p = pose.Pose(self.model(pose.sample(image, crop)), w, h, crop)
        self.crop = pose.next_crop(p, self.crop)
        self._gestures(p, int(t * 1000), t)
        self._presence(p.width(), t)
        self.count += 1
        self.busy += time.monotonic() - t
        return 0 if self.in_a_row or t - self.seen < 5 else IDLE

    def _open(self, jpeg):
        with Image.open(io.BytesIO(jpeg), formats=["JPEG"]) as image:
            if max(image.size) > LARGEST_SIDE:              # checked before anything is unpacked
                raise ValueError("picture too large")
            return np.rot90(np.asarray(image.convert("RGB")), self.turns)

    def _gestures(self, p, now, t):
        width = p.width()
        left, right = p.up(pose.LEFT_WRIST), p.up(pose.RIGHT_WRIST)
        left_x, right_x = p.side(pose.LEFT_WRIST), p.side(pose.RIGHT_WRIST)
        raised = self.raise_rule.look(now, left, right, width)
        swipe = self.swipe_rule.look(now, ((left_x, left), (right_x, right)), width)
        self.numbers.append((now, left, right, width, left_x, right_x, raised or "", " ".join(swipe or ())))
        if raised:
            self.tell({"event": "raise", "hand": raised})
        if swipe:
            self.tell({"event": "swipe", "hand": swipe[0], "direction": swipe[1]})
        if self.swipe_rule.why and t - self.noted > 1:
            self.noted = t
            hand, reason = self.swipe_rule.why
            self.tell({"event": "note", "hand": hand, "reason": reason})

    def _presence(self, width, t):
        self.in_a_row = self.in_a_row + 1 if width >= 8 else 0
        if self.in_a_row >= 3:
            self.seen = t
        there = t - self.seen < AWAY_AFTER
        if there != self.there or t - self.told > REPEAT:
            self.there, self.told = there, t
            self.tell({"event": "presence", "on": there})
