from __future__ import annotations

import asyncio
import pytest
import sys
import types

sys.modules.setdefault(
    "decky",
    types.SimpleNamespace(DECKY_PLUGIN_RUNTIME_DIR="/tmp/game-cheats-deck-test"),
)

import backend.main as plugin_main


class FakeLogger:
    def __init__(self):
        self.infos: list[str] = []
        self.errors: list[str] = []
        self.exceptions: list[str] = []

    def info(self, message: str):
        self.infos.append(message)

    def error(self, message: str):
        self.errors.append(message)

    def exception(self, message: str):
        self.exceptions.append(message)


def test_logged_callable_returns_value_and_logs_only_result_shape(monkeypatch):
    logger = FakeLogger()
    monkeypatch.setattr(plugin_main.decky, "logger", logger, raising=False)

    result = asyncio.run(
        plugin_main._logged_call(
            "search",
            lambda: [{"id": "trainer", "download_secret": "secret-value"}],
        )
    )

    assert result == [{"id": "trainer", "download_secret": "secret-value"}]
    joined = "\n".join(logger.infos + logger.errors + logger.exceptions)
    assert "GC Deck callable search started" in joined
    assert "GC Deck callable search succeeded" in joined
    assert "secret-value" not in joined


def test_logged_callable_logs_failures_without_swallowing(monkeypatch):
    logger = FakeLogger()
    monkeypatch.setattr(plugin_main.decky, "logger", logger, raising=False)

    def fail():
        raise RuntimeError("download failed for secret-token")

    with pytest.raises(RuntimeError, match="download failed"):
        asyncio.run(plugin_main._logged_call("download", fail))

    joined = "\n".join(logger.infos + logger.errors + logger.exceptions)
    assert "GC Deck callable download failed" in joined
    assert "RuntimeError" in joined
    assert "secret-token" not in joined


def test_download_callable_forwards_current_interface_locale(monkeypatch):
    calls = []

    class FakeBackend:
        def download(self, entry, locale):
            calls.append((entry, locale))
            return {**entry, "trainer_path": "/tmp/trainer.exe"}

    monkeypatch.setattr(plugin_main, "_backend", lambda: FakeBackend())
    entry = {
        "id": "er",
        "game_name": "Elden Ring",
        "trainer_name": "Elden Ring Trainer",
        "origin": "fling_main",
    }

    result = asyncio.run(plugin_main.Plugin().download(entry, "zh-CN"))

    assert result["trainer_path"] == "/tmp/trainer.exe"
    assert calls == [(entry, "zh-CN")]


def test_search_callable_forwards_current_interface_locale(monkeypatch):
    calls = []

    class FakeBackend:
        def search_with_candidates(self, query, locale):
            calls.append((query, locale))
            return {"results": [], "candidates": []}

    monkeypatch.setattr(plugin_main, "_backend", lambda: FakeBackend())

    result = asyncio.run(plugin_main.Plugin().search_with_candidates("Elden Ring", "zh-CN"))

    assert result == {"results": [], "candidates": []}
    assert calls == [("Elden Ring", "zh-CN")]
