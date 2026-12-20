"""The server: takes pictures from the mirror app, tells Home Assistant what it saw."""
import json
import os
import queue
import signal
import socket
import struct
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

from . import __version__, link
from .pose import Model
from .watcher import BROKEN, Watcher

PACE = 0.08             # seconds between pictures while somebody is there
TOO_OLD = 1.5           # seconds: a late gesture is dropped, never replayed
MOST_GUESTS = 8         # connections handled at the same time


def log(*words):
    print(time.strftime("%H:%M:%S"), *words, flush=True)


class Teller(threading.Thread):
    """Tells Home Assistant, on its own thread so a slow answer never holds up the pictures."""

    def __init__(self, webhook):
        super().__init__(daemon=True)
        self.webhook, self.todo = webhook, queue.Queue(100)

    def __call__(self, message):
        log(message)
        try:
            self.todo.put_nowait((time.monotonic(), message))
        except queue.Full:
            log("Home Assistant is not answering, message dropped")

    def run(self):
        while True:
            made, message = self.todo.get()
            for _ in range(3):
                if message["event"] != "presence" and time.monotonic() - made > TOO_OLD:
                    log("gesture too old, dropped")
                    break
                try:
                    request = urllib.request.Request(self.webhook, json.dumps(message).encode(),
                                                     {"Content-Type": "application/json"})
                    with urllib.request.urlopen(request, timeout=3) as answer:
                        answer.read()
                    break
                except urllib.error.HTTPError as e:         # status code only: the full text could hold the secret address
                    log("Home Assistant: HTTPError", e.code)
                    time.sleep(0.3)
                except Exception as e:  # noqa: BLE001
                    log("Home Assistant:", type(e).__name__)
                    time.sleep(0.3)


class Server:
    def __init__(self, key, watcher):
        self.key, self.watcher = key, watcher
        self.current = None
        self.one_at_a_time = threading.Lock()
        self.guests = threading.BoundedSemaphore(MOST_GUESTS)

    def listen(self, port):
        threading.Thread(target=self._away_watchdog, daemon=True).start()
        with socket.create_server(("0.0.0.0", port)) as s:
            log(f"Paneturner {__version__} is waiting for the mirror")
            while True:
                sock = s.accept()[0]
                if self.guests.acquire(blocking=False):
                    threading.Thread(target=self.guest, args=(sock,), daemon=True).start()
                else:
                    sock.close()

    def _away_watchdog(self):
        while True:
            time.sleep(5)
            if self.one_at_a_time.acquire(blocking=False):
                try:
                    self.watcher.check_away()
                finally:
                    self.one_at_a_time.release()

    def guest(self, sock):
        try:
            with sock:
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                line = link.accept(sock, self.key)
                old = self.current
                if old:                             # the mirror came back before its old line timed out
                    try:
                        old.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                with self.one_at_a_time:
                    self.current = sock
                    self.watcher.new_connection()
                    try:
                        self.pictures(line)
                    finally:
                        self.current = None
        except Exception as e:  # noqa: BLE001
            log("connection ended:", type(e).__name__, e)
        finally:
            self.guests.release()

    def pictures(self, line):
        log("mirror connected")
        line.sock.settimeout(45)
        while True:
            t = time.monotonic()
            jpeg = line.receive()
            if not jpeg:
                log("the camera gave no picture")
                wait = 0
            else:
                wait = self.watcher.picture(jpeg)
                if wait == 0:
                    wait = max(0, int((PACE - (time.monotonic() - t)) * 1000))
                elif wait == BROKEN:
                    log("broken picture: asking the app to open the camera again")
            line.send(struct.pack(">i", wait))


def statistics(watcher):
    while True:
        count, busy = watcher.count, watcher.busy
        time.sleep(60)
        n = watcher.count - count
        if n:
            log(f"{n / 60:.1f} looks a second, {(watcher.busy - busy) / n * 1000:.0f} ms each, "
                f"somebody there: {watcher.there}")


def settings():
    key, webhook = os.environ.get("PANETURNER_KEY", ""), os.environ.get("PANETURNER_WEBHOOK", "")
    if len(key) < 32:
        sys.exit("PANETURNER_KEY is missing or shorter than 32 characters. Make one with: openssl rand -hex 32")
    parsed = urllib.parse.urlsplit(webhook)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        sys.exit("PANETURNER_WEBHOOK must be the http(s) address of the Home Assistant webhook")
    rotate = os.environ.get("PANETURNER_ROTATE", "270")
    if rotate not in ("0", "90", "180", "270"):
        sys.exit("PANETURNER_ROTATE must be 0, 90, 180 or 270")
    return key.encode(), webhook, int(rotate)


def main():
    key, webhook, rotate = settings()
    teller = Teller(webhook)
    teller.start()
    watcher = Watcher(Model(os.environ.get("PANETURNER_MODEL", "/app/movenet.tflite")), teller, rotate)
    threading.Thread(target=statistics, args=(watcher,), daemon=True).start()

    def save_numbers(*_):
        try:
            snapshot = list(watcher.numbers.copy())
            tmp = "/tmp/numbers.json.tmp"
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                json.dump(snapshot, f)
            os.replace(tmp, "/tmp/numbers.json")
            log("body numbers written to /tmp/numbers.json")
        except Exception as e:  # noqa: BLE001
            log("could not write body numbers:", type(e).__name__)

    if hasattr(signal, "SIGUSR1"):
        signal.signal(signal.SIGUSR1, save_numbers)
    Server(key, watcher).listen(18097)


if __name__ == "__main__":
    main()
