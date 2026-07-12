import json
import inspect
import sys
import types


sys.modules.setdefault(
    "decky",
    types.SimpleNamespace(DECKY_PLUGIN_RUNTIME_DIR="/tmp/game-cheats-deck-test"),
)

import backend.main as plugin_main


def test_plugin_config_reads_only_base_url_next_to_main(tmp_path, monkeypatch):
    config_path = tmp_path / "game_cheats_deck_config.json"
    config_path.write_text(
        json.dumps({"base_url": "https://mirror.example"}),
        encoding="utf-8",
    )

    monkeypatch.setattr(plugin_main, "_plugin_dir", lambda: tmp_path)
    monkeypatch.delenv("GAME_CHEATS_DECK_API_BASE_URL", raising=False)

    config = plugin_main._mirror_config()

    assert config.base_url == "https://mirror.example"
    assert not hasattr(config, "api_token")


def test_plugin_config_defaults_to_production_worker(tmp_path, monkeypatch):
    monkeypatch.setattr(plugin_main, "_plugin_dir", lambda: tmp_path)
    monkeypatch.delenv("GAME_CHEATS_DECK_API_BASE_URL", raising=False)

    assert plugin_main._mirror_config().base_url == "https://game-cheats-deck-api.378206901.workers.dev"


def test_plugin_config_honors_game_cheats_deck_api_base_url(tmp_path, monkeypatch):
    monkeypatch.setattr(plugin_main, "_plugin_dir", lambda: tmp_path)
    monkeypatch.setenv("GAME_CHEATS_DECK_API_BASE_URL", "https://override.example")

    assert plugin_main._mirror_config().base_url == "https://override.example"


def test_plugin_defines_decky_lifecycle_methods():
    assert inspect.iscoroutinefunction(plugin_main.Plugin._main)
    assert inspect.iscoroutinefunction(plugin_main.Plugin._unload)
