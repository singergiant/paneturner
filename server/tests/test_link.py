"""The encrypted line: wrong keys, changed messages, strangers, and the app's own Link.java against this server."""
import glob
import os
import shutil
import socket
import struct
import subprocess
import threading

import pytest

from paneturner import link

KEY = b"k" * 64
ROOT = os.path.join(os.path.dirname(__file__), "..", "..")


def server(handle, key=KEY):
    """Runs handle(line) for one guest. Returns the port and a list that gets the error, if any."""
    s, errors = socket.create_server(("127.0.0.1", 0)), []

    def run():
        sock = s.accept()[0]
        with sock, s:
            try:
                handle(link.accept(sock, key, 2))
            except OSError as e:
                errors.append(e)
    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return s.getsockname()[1], errors, thread


def echo_length(line):
    while True:
        line.send(struct.pack(">i", len(line.receive())))


def test_messages_arrive():
    port, _, _ = server(echo_length)
    line = link.connect("127.0.0.1", port, KEY)
    for n in (0, 1, 50_000, 3):
        line.send(b"x" * n)
        assert struct.unpack(">i", line.receive())[0] == n


def test_app_with_the_wrong_key_is_refused():
    port, errors, thread = server(echo_length)
    with pytest.raises(OSError):
        link.connect("127.0.0.1", port, b"w" * 64)
    thread.join(5)
    assert "wrong key" in str(errors[0])


def test_app_refuses_a_server_that_does_not_know_the_key():
    """A false server may skip our check, but cannot answer the app's."""
    s = socket.create_server(("127.0.0.1", 0))

    def run():
        sock = s.accept()[0]
        sock.sendall(link.HELLO + bytes(16))
        sock.recv(48)
        sock.sendall(bytes(32))
    threading.Thread(target=run, daemon=True).start()
    with pytest.raises(link.LinkError, match="does not know the key"):
        link.connect("127.0.0.1", s.getsockname()[1], KEY)


def test_pictures_are_not_readable_on_the_wire():
    a, b = socket.socketpair()
    line = link.Link(a, KEY, b"s" * 16, b"c" * 16, False)
    line.send(b"a very private picture")
    assert b"private" not in b.recv(1000)


@pytest.mark.parametrize("trick", ["change", "repeat", "swap", "send back"])
def test_tampering_ends_the_line(trick):
    a, b = socket.socketpair()
    app = link.Link(a, KEY, b"s" * 16, b"c" * 16, False)
    app.send(b"one")
    one = b.recv(1000)
    app.send(b"two")
    two = b.recv(1000)
    c, d = socket.socketpair()
    reader = link.Link(d, KEY, b"s" * 16, b"c" * 16, trick != "send back")
    c.sendall({"change": one[:-1] + bytes([one[-1] ^ 1]), "repeat": one + one, "swap": two + one, "send back": one}[trick])
    with pytest.raises(link.LinkError, match="changed"):
        reader.receive()
        reader.receive()


@pytest.mark.parametrize("length", [-1, 0, 15, 2**31 - 1])
def test_silly_lengths_are_refused(length):
    a, b = socket.socketpair()
    a.sendall(struct.pack(">i", length))
    with pytest.raises(link.LinkError, match="bad length"):
        link.Link(b, KEY, b"s" * 16, b"c" * 16, True).receive()


def test_a_stranger_who_says_nothing_is_dropped():
    port, errors, thread = server(echo_length)
    with socket.create_connection(("127.0.0.1", port)):
        thread.join(5)
    assert not thread.is_alive() and errors


@pytest.mark.skipif(not shutil.which("javac"), reason="needs a JDK")
def test_the_real_app_code_speaks_the_same_language(tmp_path):
    source = glob.glob(os.path.join(ROOT, "mirror-app", "src", "**", "Link.java"), recursive=True)
    probe = os.path.join(os.path.dirname(__file__), "LinkProbe.java")
    subprocess.run(["javac", "-d", str(tmp_path), *source, probe], check=True)

    def probe_run(port, key):
        return subprocess.run(["java", "-cp", str(tmp_path), "io.github.singergiant.paneturner.LinkProbe", str(port), key],
                              check=False, capture_output=True, text=True, timeout=30)
    port, _, _ = server(echo_length)
    assert probe_run(port, KEY.decode()).stdout.split() == ["0", "1", "50000", "3"]
    port, errors, thread = server(echo_length)
    assert probe_run(port, "w" * 64).returncode != 0
    thread.join(5)
    assert "wrong key" in str(errors[0])
