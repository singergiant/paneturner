"""Settings validation, Home Assistant delivery and connection error handling."""
import urllib.error

import pytest

from paneturner import __main__ as main_mod


def test_settings_validation(monkeypatch):
    monkeypatch.setenv("PANETURNER_KEY", "a" * 32)
    monkeypatch.setenv("PANETURNER_WEBHOOK", "http://192.0.2.5:8123/api/webhook/test")
    monkeypatch.setenv("PANETURNER_ROTATE", "270")
    assert main_mod.settings() == (b"a" * 32, "http://192.0.2.5:8123/api/webhook/test", 270)

    monkeypatch.setenv("PANETURNER_KEY", "short")
    with pytest.raises(SystemExit):
        main_mod.settings()

    monkeypatch.setenv("PANETURNER_KEY", "a" * 32)
    monkeypatch.setenv("PANETURNER_WEBHOOK", "http://")
    with pytest.raises(SystemExit):
        main_mod.settings()

    monkeypatch.setenv("PANETURNER_WEBHOOK", "http://192.0.2.5:8123/api/webhook/test")
    monkeypatch.setenv("PANETURNER_ROTATE", "45")
    with pytest.raises(SystemExit):
        main_mod.settings()


def test_teller_logs_http_status_without_leaking_webhook(monkeypatch):
    secret_url = "http://192.0.2.5:8123/api/webhook/super-secret-token"
    logged = []
    monkeypatch.setattr(main_mod, "log", lambda *a: logged.append(" ".join(map(str, a))))
    monkeypatch.setattr(main_mod.time, "sleep", lambda _: None)

    def fail(*_, **__):
        raise urllib.error.HTTPError(secret_url, 403, "Forbidden", {}, None)

    monkeypatch.setattr(main_mod.urllib.request, "urlopen", fail)
    teller = main_mod.Teller(secret_url)
    teller.todo.put((main_mod.time.monotonic(), {"event": "presence", "on": True}))

    # Run a single delivery attempt loop by breaking after the first item via StopIteration
    orig_get = teller.todo.get
    calls = 0

    def one_get():
        nonlocal calls
        calls += 1
        if calls > 1:
            raise StopIteration
        return orig_get()

    monkeypatch.setattr(teller.todo, "get", one_get)
    with pytest.raises(StopIteration):
        teller.run()

    assert any("HTTPError 403" in line for line in logged)
    assert all("super-secret-token" not in line for line in logged)


def test_teller_drops_stale_gesture(monkeypatch):
    logged, sent = [], []
    monkeypatch.setattr(main_mod, "log", lambda *a: logged.append(" ".join(map(str, a))))
    monkeypatch.setattr(main_mod.urllib.request, "urlopen", lambda *a, **kw: sent.append(a))

    teller = main_mod.Teller("http://192.0.2.5:8123/api/webhook/test")
    teller.todo.put((main_mod.time.monotonic() - main_mod.TOO_OLD - 1, {"event": "swipe", "hand": "right", "direction": "left"}))

    orig_get = teller.todo.get
    calls = 0

    def one_get():
        nonlocal calls
        calls += 1
        if calls > 1:
            raise StopIteration
        return orig_get()

    monkeypatch.setattr(teller.todo, "get", one_get)
    with pytest.raises(StopIteration):
        teller.run()

    assert not sent
    assert any("gesture too old" in line for line in logged)
