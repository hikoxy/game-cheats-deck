from __future__ import annotations

import json
from pathlib import Path


def test_plugin_manifest_uses_api_version_one_for_decky_callables():
    root = Path(__file__).resolve().parents[2]
    manifest = json.loads((root / "plugin.json").read_text(encoding="utf-8"))

    assert manifest["api_version"] == 1
    assert manifest["flags"] == []


def test_public_release_metadata_is_consistently_versioned():
    root = Path(__file__).resolve().parents[2]
    package = json.loads((root / "package.json").read_text(encoding="utf-8"))
    manifest = json.loads((root / "plugin.json").read_text(encoding="utf-8"))

    assert package["name"] == "game-cheats-deck"
    assert package["version"] == "0.1.2"
    assert package["author"] == "hikoxy"
    assert package["license"] == "GPL-3.0-only"
    assert manifest["name"] == "GC Deck"
    assert manifest["version"] == "0.1.2"
    assert manifest["author"] == "hikoxy"


def test_package_includes_title_translations_for_local_search():
    root = Path(__file__).resolve().parents[2]
    packager = (root / "tools" / "package_decky.py").read_text(encoding="utf-8")

    assert 'root / "data" / "title-translations.json"' in packager
    assert 'stage_plugin / "game_cheats_deck" / "title-translations.json"' in packager


def test_packaging_and_example_config_have_no_token_mode():
    root = Path(__file__).resolve().parents[2]
    package = json.loads((root / "package.json").read_text(encoding="utf-8"))
    config = json.loads(
        (root / "game_cheats_deck_config.example.json").read_text(encoding="utf-8")
    )
    python_packager = (root / "tools" / "package_decky.py").read_text(encoding="utf-8")
    powershell_packager = (root / "tools" / "package-decky.ps1").read_text(encoding="utf-8")

    assert "package:local" not in package["scripts"]
    assert config == {"base_url": "https://game-cheats-deck-api.378206901.workers.dev"}
    assert "include-local-token" not in python_packager.lower()
    assert "api-token.txt" not in python_packager.lower()
    assert "includelocaltoken" not in powershell_packager.lower()
    assert "api-token.txt" not in powershell_packager.lower()
