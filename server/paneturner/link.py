"""The line between the mirror app and the server: both sides prove they know the key, then everything is encrypted.

    server -> app     "PTN1", 16 random bytes S
    app    -> server  16 random bytes C, HMAC(key, "app" S C)
    server -> app     HMAC(key, "server" S C)          the app sends no picture before this checks out

Each direction then gets its own AES-256-GCM key, HMAC(key, "up" S C) and HMAC(key, "down" S C). A message is
a 4-byte length followed by the encrypted bytes. The nonce is the message's number and is never sent, so a
repeated, dropped or reordered message fails to decrypt and ends the connection.

Not covered: forward secrecy. Somebody who records the traffic and later learns the key can read it.
"""
import hashlib
import hmac
import os
import socket
import struct
import time

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HELLO = b"PTN1"
TAG = 16
LARGEST = 2_000_000


class LinkError(ConnectionError):
    pass


def _receive(sock, n, deadline=None):
    data = b""
    while len(data) < n:
        if deadline is not None:
            left = deadline - time.monotonic()
            if left <= 0:
                raise LinkError("too slow")
            sock.settimeout(left)
        part = sock.recv(n - len(data))
        if not part:
            raise LinkError("closed")
        data += part
    return data


def _mac(key, label, both):
    return hmac.new(key, label + both, hashlib.sha256).digest()


class Link:
    def __init__(self, sock, key, server_nonce, app_nonce, is_server):
        both = server_nonce + app_nonce
        up, down = (AESGCM(_mac(key, label, both)) for label in (b"up", b"down"))
        self.sock = sock
        self.tx, self.rx = (down, up) if is_server else (up, down)
        self.sent = self.received = 0

    def send(self, plain):
        length = struct.pack(">i", len(plain) + TAG)
        self.sock.sendall(length + self.tx.encrypt(self.sent.to_bytes(12, "big"), plain, length))
        self.sent += 1

    def receive(self):
        length = _receive(self.sock, 4)
        n = struct.unpack(">i", length)[0]
        if not TAG <= n <= LARGEST + TAG:
            raise LinkError("bad length")
        try:
            plain = self.rx.decrypt(self.received.to_bytes(12, "big"), _receive(self.sock, n), length)
        except InvalidTag:
            raise LinkError("message was changed on the way") from None
        self.received += 1
        return plain


def accept(sock, key, seconds=6):
    """Server side of the greeting. Raises LinkError when the other side does not know the key."""
    deadline = time.monotonic() + seconds
    mine = os.urandom(16)
    sock.settimeout(seconds)
    sock.sendall(HELLO + mine)
    theirs, proof = _receive(sock, 16, deadline), _receive(sock, 32, deadline)
    if not hmac.compare_digest(proof, _mac(key, b"app", mine + theirs)):
        raise LinkError("wrong key")
    sock.sendall(_mac(key, b"server", mine + theirs))
    return Link(sock, key, mine, theirs, True)


def connect(host, port, key, seconds=6):
    """App side of the greeting, for the tests. The real one is Link.java."""
    sock = socket.create_connection((host, port), seconds)
    try:
        if _receive(sock, 4) != HELLO:
            raise LinkError("not a Paneturner server")
        theirs, mine = _receive(sock, 16), os.urandom(16)
        sock.sendall(mine + _mac(key, b"app", theirs + mine))
        if not hmac.compare_digest(_receive(sock, 32), _mac(key, b"server", theirs + mine)):
            raise LinkError("the server does not know the key")
    except BaseException:
        sock.close()
        raise
    return Link(sock, key, theirs, mine, False)
