"""Scripted hands: ten looks a second with noise and one look in five lost, as from a real camera."""
import itertools
import random

import pytest

from paneturner.rules import LOST, RaiseRule, SwipeRule

RIGHT, LEFT = (-60, -155), (75, -148)       # (x, up) of each hand hanging down
ROUNDS = 200


def play(right, left, seed, lose=0.2):
    """right and left: [(seconds, x, up), ...] after standing still for 1.5 s."""
    rnd, rule, seen, t = random.Random(seed), SwipeRule(), [], 0.0

    def whole(rest, way):
        way = [(0, *rest), (1.5, *rest)] + [(1.5 + a, x, u) for a, x, u in way]
        return way + [(20, *way[-1][1:])]

    def at(way):
        for a, b in itertools.pairwise(way):
            if a[0] <= t < b[0]:
                f = (t - a[0]) / (b[0] - a[0])
                return tuple(a[k] + (b[k] - a[k]) * f + rnd.gauss(0, 4) for k in (1, 2))

    ways = whole(LEFT, left), whole(RIGHT, right)
    end = max(way[-2][0] for way in ways) + 1
    while t < end:
        hands = [(x, LOST if rnd.random() < lose else up) for x, up in map(at, ways)]
        hit = rule.look(int(t * 1000) + 1, hands, 40 + rnd.randint(-3, 3))
        t += 0.098
        if hit:
            seen.append(hit[1])
    return seen


def mirrored(way):
    return [(a, -x, up) for a, x, up in way[:-1]] + [(way[-1][0], *LEFT)]


INWARD = [(0.3, -110, -90), (0.7, 55, -85), (1.0, 45, -95), (1.4, *RIGHT)]
FROM_HIP = [(0.4, 45, -88), (0.6, 35, -95), (1.0, *RIGHT)]
OUTWARD = [(0.35, 45, -90), (0.5, 50, -88), (0.9, -115, -85), (1.1, -110, -95), (1.5, *RIGHT)]
OUTWARD_SLOW = [(0.35, 45, -90), (1.2, 50, -88), (1.6, -115, -85), (1.8, -110, -95), (2.2, *RIGHT)]


def then(first, second):
    return first + [(2.2, *RIGHT)] + [(2.2 + a, x, up) for a, x, up in second]


CASES = {
    "right hand to the left": (INWARD, [], ["left"]),
    "left hand to the right": ([], mirrored(INWARD), ["right"]),
    "right hand to the right": (OUTWARD, [], ["right"]),
    "right hand to the right, with a pause": (OUTWARD_SLOW, [], ["right"]),
    "left hand to the left": ([], mirrored(OUTWARD), ["left"]),
    "straight from the hip": (FROM_HIP, [], ["left"]),
    "at chest height": ([(0.4, -150, -20), (0.8, 50, -20), (1.3, -100, -30), (1.7, *RIGHT)], [], ["left"]),
    "two in a row": (then(INWARD, INWARD), [], ["left", "left"]),
    "left, then right": (then(INWARD, OUTWARD), [], ["left", "right"]),
    "raised straight up": ([(0.5, -70, 60), (1.2, -70, 60), (1.7, *RIGHT)], [], []),
    "lifted out to the side": ([(0.5, -150, -20), (1.2, -150, -20), (1.7, *RIGHT)], [], []),
    "touching the face": ([(0.5, -12, 60), (1.5, -12, 60), (2, *RIGHT)], [], []),
    "phone in one hand": ([(0.6, -15, -50), (3, -15, -50), (3.5, *RIGHT)], [], []),
    "phone in both hands": ([(0.6, 5, -50), (3, 5, -50), (3.6, *RIGHT)], [(0.6, 5, -50), (3, 5, -50), (3.6, *LEFT)], []),
    "hands on hips": ([(0.5, -75, -105), (2, -75, -105), (2.5, *RIGHT)], [(0.5, 75, -105), (2, 75, -105), (2.5, *LEFT)], []),
    "arms swinging while walking": ([(0.4, -30, -135), (0.8, -80, -155), (1.2, -30, -135), (1.6, *RIGHT)],
                                    [(0.4, 80, -155), (0.8, 30, -135), (1.2, 80, -155)], []),
}


@pytest.mark.parametrize("name", CASES)
def test_swipe(name):
    right, left, expected = CASES[name]
    good = sum(play(right, left, seed) == expected for seed in range(ROUNDS))
    assert good >= 0.95 * ROUNDS, f"{good} of {ROUNDS}"


def test_nobody_in_view_never_swipes():
    rnd, rule = random.Random(1), SwipeRule()
    for n in range(5000):
        hands = [(rnd.randint(-180, 180), rnd.choice([LOST, rnd.randint(-200, 100)])) for _ in range(2)]
        assert rule.look(n * 100 + 1, hands, rnd.choice([-100, 2, 3])) is None


def raises(ups, width=40):
    rule = RaiseRule()
    return [hit for n, up in enumerate(ups) if (hit := rule.look(n * 100 + 1, -150, up, width))]


def test_one_raise_counts_once():
    assert raises([-150] * 10 + [0, 80, 90, LOST, 85] + [-150] * 5) == ["right"]


def test_hand_already_up_does_not_count():
    assert raises([80] * 20) == []


def test_raise_needs_a_person_at_the_right_distance():
    assert raises([-150] * 10 + [80] * 3, width=5) == []


def test_old_looks_are_ignored():
    rule = RaiseRule()
    for n in range(10):
        rule.look(n * 100 + 1, -150, -150, 40)
    assert rule.look(500, -150, 90, 40) is None
