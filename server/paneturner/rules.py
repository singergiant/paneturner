"""The two gesture rules. They only ever see a few numbers per picture, never the picture itself.

Units, so the rules work for any person at any distance:
  width   how wide the shoulders are, in % of the picture's width
  up      how far a wrist is above the shoulders, in % of shoulder width (negative = below)
  x       how far a wrist is sideways from the middle of the shoulders, in % of shoulder width,
          growing towards the person's left
LOST stands for "this wrist was not seen".
"""
LOST = -999
HANDS = ("left", "right")
LONG_AGO = -10**9


class RaiseRule:
    """A hand that was hanging down goes above the shoulders while a person stands steadily in view."""

    UP = 40                 # the hand counts as raised above this
    DOWN = -60              # ... and as hanging down below this
    NARROW, WIDE = 20, 50   # shoulder widths of somebody standing in front of the mirror
    SPAN = 2500             # ms: the looks used to judge "steady" may not be older than this
    REST = 1000             # ms between two gestures

    def __init__(self, keep=7, need=5):
        self.keep, self.need = keep, need
        self.last = -1
        self.recent = []
        self.armed = [False, False]
        self.downs = [0, 0]
        self.fired = LONG_AGO

    def look(self, t, left, right, width):
        """t in ms, left and right = `up` of each wrist. Returns "left", "right" or None."""
        if t <= self.last:
            return None
        self.last = t
        self.recent = (self.recent + [(t, self.NARROW <= width <= self.WIDE)])[-self.keep:]
        steady = sum(ok for _, ok in self.recent) >= self.need and t - self.recent[0][0] < self.SPAN
        hit = None
        for i, up in enumerate((left, right)):
            if not steady:
                self.armed[i] = False
            if up == LOST:
                continue
            if up < self.DOWN:
                self.downs[i] += 1
                if self.downs[i] >= 2 and steady:
                    self.armed[i] = True
            else:
                self.downs[i] = 0
                if up > self.UP and self.armed[i]:
                    self.armed[i] = False
                    hit = HANDS[i]
        if hit and t - self.fired >= self.REST:
            self.fired = t
            return hit
        return None


class SwipeRule:
    """Swipes to the left and right with either hand, at waist height or higher.

    Motion blur often leaves only one clear look on each side of the body, so the rule asks where the hand
    was, not for its whole path. After a swipe the hand must hang down again before it can swipe once more;
    that is what stops the returning arm from turning the page back.

    Inward means from the hand's own side over the middle of the body. A hand first seen out to the side
    counts at once. Otherwise, lifting the hand across the body to swipe outward looks exactly the same, so
    the rule waits for what comes next: out to the side while still lifted = outward, anything else = inward.
    """

    LOW = -115              # `up` above this = lifted (about waist height)
    DOWN = -120             # `up` below this = hanging down
    OWN = -35               # on its own side of the body
    OUT = -80               # clearly out to the side
    ACROSS = 20             # clearly over the middle
    BARELY = 5              # just over the middle: only counts when the hand is fast
    FAST = 200              # % of shoulder width per second
    MIDDLE = -45            # from here on a hand is "in the middle", for the both-hands check
    WINDOW = 1200           # ms from its own side to the middle
    HOLD = 600              # ms after the hand was last seen in the middle before deciding "inward"
    LONGEST = 2000          # ms: a hand that stays in the middle longer is not swiping
    TOGETHER = 500          # ms: both hands in the middle within this = holding something
    REST = 700              # ms between two gestures
    NARROW, WIDE = 16, 55
    SPAN = 2500

    def __init__(self, keep=7, need=5):
        self.keep, self.need = keep, need
        self.last = -1
        self.recent = []
        self.armed = [False, False]
        self.downs = [0, 0]
        self.own = [None, None]             # (t, x) when last seen on its own side
        self.out = [LONG_AGO, LONG_AGO]     # when last seen clearly out to the side, lifted
        self.middle = [LONG_AGO, LONG_AGO]  # when last seen in the middle, lifted
        self.waiting = [None, None]         # (first, latest) look in the middle while the direction is open
        self.fired = LONG_AGO
        self.why = None                     # (hand, reason) when a sweep was seen but not counted; for the log

    def look(self, t, hands, width):
        """t in ms, hands = ((x, up) left, (x, up) right). Returns (hand, direction) or None."""
        self.why = None
        if t <= self.last:
            return None
        self.last = t
        self.recent = (self.recent + [(t, self.NARROW <= width <= self.WIDE)])[-self.keep:]
        steady = sum(ok for _, ok in self.recent) >= self.need and t - self.recent[0][0] < self.SPAN
        seen = [self._own_side(i, x, up) for i, (x, up) in enumerate(hands)]
        for i, p in enumerate(seen):
            if p and p[1] > self.LOW and p[0] > self.MIDDLE:
                self.middle[i] = t
        hit = None
        for i, p in enumerate(seen):
            hit = self._hand(i, p, t, steady) or hit
        if hit and t - self.fired >= self.REST:
            self.fired = t
            self.why = None
            return hit
        if hit:
            self.why = hit[0], "too soon after the last one"
        return None

    @staticmethod
    def _own_side(i, x, up):
        """The same numbers for both hands: x < 0 = the hand's own side, x > 0 = across the body."""
        if up == LOST or up > 100 or abs(x) > 180:
            return None
        return (-x if i == 0 else x), up

    def _hand(self, i, p, t, steady):
        hand, other = HANDS[i], 1 - i
        inward, outward = HANDS[other], HANDS[i]
        hit = None
        if not steady:
            self.armed[i] = False
            self.waiting[i] = None
        if self.waiting[i]:
            go = self._decide(i, p, t, inward, outward)
            if go:
                hit = hand, go
                self.waiting[i] = None
        if not p:
            return hit
        x, up = p
        if up < self.DOWN:
            self.downs[i] += 1
            if self.downs[i] >= 2 and steady:
                self.armed[i] = True
        else:
            self.downs[i] = 0
        if self._crossed(i, x, up, t):
            self.own[i] = None
            if self.armed[i]:
                self.armed[i] = False
                if t - self.middle[other] <= self.TOGETHER:
                    self.why = hand, "both hands in the middle"
                elif t - self.out[i] <= self.WINDOW:
                    hit = hand, inward
                else:
                    self.waiting[i] = (t, t)
            elif not self.waiting[i]:
                self.why = hand, "hand had not dropped to the side first" if steady else "person not steady in view"
        if x <= self.OWN:
            self.own[i] = (t, x)
        if x <= self.OUT and up > self.LOW:
            self.out[i] = t
        return hit

    def _crossed(self, i, x, up, t):
        own = self.own[i]
        if up <= self.LOW or not own or t - own[0] > self.WINDOW:
            return False
        return x >= self.ACROSS or (x >= self.BARELY and (x - own[1]) * 1000 / (t - own[0]) >= self.FAST)

    def _decide(self, i, p, t, inward, outward):
        """The hand crossed without having been out to the side: which way was it going?"""
        first, latest = self.waiting[i]
        if t - self.middle[1 - i] <= self.TOGETHER:
            self.waiting[i] = None
            self.why = HANDS[i], "both hands in the middle"
            return None
        if p and p[1] > self.LOW and p[0] <= self.OUT:
            return outward
        if p and p[1] < self.DOWN:
            return inward
        if p and p[1] > self.LOW and p[0] >= self.BARELY and t - first < self.LONGEST:
            self.waiting[i] = (first, t)
            return None
        if t - latest >= self.HOLD:
            self.waiting[i] = None
            return inward if t - first < self.LONGEST else None
        return None
