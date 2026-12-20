# How it works

## Pipeline

1. **Mirror app** ([`mirror-app/`](../mirror-app)) — holds the camera only while connected, sends one `640×480` JPEG at a time, and waits for the server's reply (milliseconds until the next frame): ~10 fps while someone is present, ~2–3 fps when idle.
2. **[`pose.py`](../server/paneturner/pose.py)** — rotates the frame upright, crops around the person, and runs MoveNet Lightning to locate shoulders and wrists. Coordinates are normalized to shoulder widths so rules work across heights and distances.
3. **[`rules.py`](../server/paneturner/rules.py)** — pure-Python gesture state machines (`SwipeRule`, `RaiseRule`) that only consume those numbers and can be unit-tested without a camera.
4. **[`watcher.py`](../server/paneturner/watcher.py)** — tracks presence, guards against blank camera sessions (stopping reopens after 3 blank streaks so pitch-black rooms stay quiet), and forwards events.
5. **Home Assistant** ([`paneturner.yaml`](../home-assistant/paneturner.yaml)) — receives webhook JSON, filters by your dashboard settings, logs the result, and switches panes.

**Why a server?** MoveNet takes ~25 ms on a small home server vs. ~150 ms on the Mirror itself. Replaying recorded swipes at the Mirror's slower frame rate missed over a third of them because fast hands blur mid-sweep.

## The swipe rule

Motion blur often leaves only one clear frame on each side of the body, so `SwipeRule` checks positions rather than a full trajectory:

- **Inward swipe:** hand seen on its own side, then across the body's midline.
- **Outward swipe:** lifting a hand across your body to swipe outward initially looks identical to an inward swipe. If the hand wasn't clearly out to the side beforehand, the rule waits up to `0.6 s`—moving out to the side while still lifted counts as outward, otherwise inward.
- **No flip-backs:** after firing, the hand must drop back down before arming again.
- **False-positive guard:** both hands in the middle at once (holding a phone or mug) are ignored.

All thresholds live at the top of `SwipeRule` and `RaiseRule` in [`rules.py`](../server/paneturner/rules.py) with units. They were tuned on recordings from one person—start there if you need to adjust sensitivity.

## Inspecting body numbers

Dump the last ~20 minutes of numeric coordinates from memory:

```bash
docker kill -s USR1 paneturner
docker exec paneturner cat /tmp/numbers.json > numbers.json
```

Each row is `[t_ms, left_up, right_up, shoulder_width_pct, left_x, right_x, raise_hit, swipe_hit]`, where `-999` means the wrist was not detected. No images are included, though timestamps and movement still reflect room activity—review before sharing.

## Adding a gesture

1. Add a rule class with a `look(...)` method in [`server/paneturner/rules.py`](../server/paneturner/rules.py) and scripted positive + negative cases (e.g., scratching your nose) in [`server/tests/test_rules.py`](../server/tests/test_rules.py).
2. Wire it into `Watcher._gestures()` in [`server/paneturner/watcher.py`](../server/paneturner/watcher.py) and emit `{"event": "<name>", "hand": ...}`.
3. Accept the new event name in the `Paneturner - gesture` automation in [`home-assistant/paneturner.yaml`](../home-assistant/paneturner.yaml).

Pull requests are welcome. Never include photos of people, private IP addresses, or keys.
