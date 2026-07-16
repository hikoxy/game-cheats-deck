import json
from email.message import Message
from urllib.error import HTTPError, URLError

import pytest

from game_cheats_deck.mirror import MirrorClient, MirrorConfig, MirrorError


class FakeResponse:
    def __init__(self, payload):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def read(self):
        return json.dumps(self.payload).encode("utf-8")


def test_fling_index_uses_v1_endpoint_without_refresh_query_or_authorization(monkeypatch):
    seen = {}

    def capture_urlopen(request, timeout, **kwargs):
        seen["url"] = request.full_url
        seen["authorization"] = request.get_header("Authorization")
        return FakeResponse({"fetched_at": "2026-07-01T00:00:00.000Z", "entries": []})

    monkeypatch.setattr("game_cheats_deck.mirror._open_no_redirect", capture_urlopen)
    client = MirrorClient(MirrorConfig("https://mirror.example"))

    assert client.fling_index() == {"fetched_at": "2026-07-01T00:00:00.000Z", "entries": []}
    assert seen == {
        "url": "https://mirror.example/v1/fling-index",
        "authorization": None,
    }


def test_fling_download_url_sends_only_id_without_authorization(monkeypatch):
    seen = {}

    def capture_urlopen(request, timeout, **kwargs):
        seen["url"] = request.full_url
        seen["authorization"] = request.get_header("Authorization")
        seen["body"] = json.loads(request.data.decode("utf-8"))
        return FakeResponse({"url": "https://flingtrainer.com/download.zip"})

    monkeypatch.setattr("game_cheats_deck.mirror._open_no_redirect", capture_urlopen)
    client = MirrorClient(MirrorConfig("https://mirror.example"))

    assert client.fling_download_url({"id": "elden", "url": "https://attacker.example/file.zip"}) == {
        "url": "https://flingtrainer.com/download.zip"
    }
    assert seen == {
        "url": "https://mirror.example/v1/fling-download-url",
        "authorization": None,
        "body": {"id": "elden"},
    }


def test_client_uses_configured_timeout_and_user_agent(monkeypatch):
    seen = {}

    def capture_urlopen(request, timeout, **kwargs):
        seen["timeout"] = timeout
        seen["user_agent"] = request.get_header("User-agent")
        return FakeResponse({"entries": []})

    monkeypatch.setattr("game_cheats_deck.mirror._open_no_redirect", capture_urlopen)
    client = MirrorClient(MirrorConfig("https://mirror.example", timeout_seconds=7))

    assert client.fling_index() == {"entries": []}
    assert seen == {"timeout": 7, "user_agent": "Game-Cheats-Deck/0.1.2 (+SteamOS Decky)"}


def test_fling_index_wraps_network_failures_as_readable_errors(monkeypatch):
    def fail_urlopen(request, timeout, **kwargs):
        raise URLError("timed out")

    monkeypatch.setattr("game_cheats_deck.mirror._open_no_redirect", fail_urlopen)
    client = MirrorClient(MirrorConfig("https://mirror.example"))

    with pytest.raises(MirrorError, match="FLiNG index failed.*timed out"):
        client.fling_index()


def test_diagnostics_contains_no_token_concept(monkeypatch):
    client = MirrorClient(MirrorConfig("https://mirror.example", timeout_seconds=5))
    monkeypatch.setattr(client, "fling_index", lambda: {"entries": [{"id": "black-myth"}]})

    diagnostics = client.diagnostics()

    assert diagnostics == {
        "base_url": "https://mirror.example",
        "base_url_configured": True,
        "timeout_seconds": 5,
        "fling_ping_ok": True,
        "fling_ping_results": 1,
    }
    assert "token" not in str(diagnostics).lower()


def test_removed_private_and_report_methods_are_not_exposed():
    assert not hasattr(MirrorClient, "search")
    assert not hasattr(MirrorClient, "download_url")
    assert not hasattr(MirrorClient, "report")


def test_mirror_redirect_rejects_untrusted_hop_before_request(monkeypatch):
    requested = []

    def fake_open(request, timeout, **kwargs):
        requested.append(request.full_url)
        headers = Message()
        headers["Location"] = "https://evil.example/stolen"
        raise HTTPError(request.full_url, 302, "Found", headers, None)

    monkeypatch.setattr("game_cheats_deck.mirror._open_no_redirect", fake_open)
    client = MirrorClient(MirrorConfig("https://mirror.example"))

    with pytest.raises(MirrorError, match="unsupported redirect"):
        client.fling_index()
    assert requested == ["https://mirror.example/v1/fling-index"]


def test_mirror_redirect_supports_relative_location_and_detects_loop(monkeypatch):
    requested = []

    def relative_then_success(request, timeout, **kwargs):
        requested.append(request.full_url)
        if len(requested) == 1:
            headers = Message()
            headers["Location"] = "/v1/redirected-index"
            raise HTTPError(request.full_url, 302, "Found", headers, None)
        return FakeResponse({"entries": []})

    monkeypatch.setattr("game_cheats_deck.mirror._open_no_redirect", relative_then_success)
    client = MirrorClient(MirrorConfig("https://mirror.example"))

    assert client.fling_index() == {"entries": []}
    assert requested == [
        "https://mirror.example/v1/fling-index",
        "https://mirror.example/v1/redirected-index",
    ]

    requested.clear()

    def loop(request, timeout, **kwargs):
        requested.append(request.full_url)
        headers = Message()
        headers["Location"] = request.full_url
        raise HTTPError(request.full_url, 302, "Found", headers, None)

    monkeypatch.setattr("game_cheats_deck.mirror._open_no_redirect", loop)
    with pytest.raises(MirrorError, match="redirect loop"):
        client.fling_index()
    assert len(requested) == 1


def test_mirror_redirect_stops_after_five_hops(monkeypatch):
    requested = []

    def redirect(request, timeout, **kwargs):
        requested.append(request.full_url)
        headers = Message()
        headers["Location"] = f"/v1/fling-index?hop={len(requested)}"
        raise HTTPError(request.full_url, 302, "Found", headers, None)

    monkeypatch.setattr("game_cheats_deck.mirror._open_no_redirect", redirect)
    client = MirrorClient(MirrorConfig("https://mirror.example"))

    with pytest.raises(MirrorError, match="too many redirects"):
        client.fling_index()
    assert len(requested) == 6
