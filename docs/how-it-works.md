# How it works

## From picture to page

1. **The mirror app** (`mirror-app/`) holds the camera open while the server is connected. It sends one 640 x 480 JPEG and waits. The server's answer is how many milliseconds to wait before the next one, so the server sets the pace: about ten pictures a second with somebody in view, two or three without.
2. **`pose.py`** turns the picture upright, cuts out a square around the person and lets MoveNet find 17 body points. Only the shoulders and wrists matter. They become a few numbers measured in shoulder widths, so the same rules work for tall and short people, near and far.
3. **`rules.py`** holds the two gesture rules. They are plain Python, see only those numbers and can be tested without a camera.
4. **`watcher.py`** decides whether somebody is there and passes on what the rules found.
5. **Home Assistant** gets a webhook message and decides, with your settings, whether it counts and which page comes next.

Why a server? MoveNet takes about 25 ms on a small home server but around 150 ms on the Mirror itself. When we replayed recorded swipes with fewer looks a second, as the Mirror could manage alone, more than a third of them were missed. A swipe is fast, and a hand is often blurred in the middle of it.

## The swipe rule

Motion blur means there is often just one clear look at the hand on each side of the body. So the rule does not follow a path. It asks: *was the hand on its own side, and is it now across the middle?* Then it must hang down again before it can swipe once more. That last part matters most. Without it, the arm on its way back turns the page back.

One case is harder: to swipe your right hand to the right, you first lift it across your body, which looks just like the start of a swipe to the left. If the hand was not clearly out to the side first, the rule waits a moment (up to 0.6 seconds) to see where the hand goes next.

Both hands in the middle at once are ignored, because that is usually somebody holding a phone or a cup.

All limits are named at the top of each rule, with their units. The same numbers are used for everybody, and they come from recordings of one person. If your swipes are missed, they are the place to look.

## Look at your own numbers

```bash
docker kill -s USR1 paneturner
docker exec paneturner cat /tmp/numbers.json > numbers.json
```

This gives the last 20 minutes or so as rows of: time in ms, left wrist up, right wrist up, shoulder width, left wrist sideways, right wrist sideways, raise, swipe. `-999` means the wrist was not seen. These are body positions, not pictures, but they still show how somebody moved in front of the mirror, so think before you share them.

## Add a gesture

1. Write a class in `rules.py` with a `look(...)` method like the others, and scripted cases for it in `tests/test_rules.py`. Include things that must *not* count, such as scratching your nose.
2. Call it in `Watcher._gestures` and `tell` Home Assistant `{"event": "<name>", "hand": ...}`.
3. Let the automation "Paneturner - gesture" in `paneturner.yaml` accept the new event name.

Pull requests are welcome. Please leave out pictures of people, network addresses and keys.
