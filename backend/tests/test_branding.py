from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
RUNTIME = [
    ROOT / "backend/main.py",
    ROOT / "backend/game_cheats_deck/backend.py",
    ROOT / "backend/game_cheats_deck/binding_registry.py",
    ROOT / "backend/game_cheats_deck/launch_options.py",
    ROOT / "src/bindingActions.ts",
    ROOT / "src/bindingLifecycle.ts",
    ROOT / "src/index.tsx",
    ROOT / "tools/build_title_translations.py",
]
ACTIVE = [
    ROOT / "package.json",
    ROOT / "package-lock.json",
    ROOT / "plugin.json",
    ROOT / "src/index.tsx",
    ROOT / "src/patch.tsx",
    *RUNTIME,
    ROOT / "NOTICE",
    ROOT / "SECURITY.md",
    ROOT / "CONTRIBUTING.md",
]


def test_active_product_uses_new_brand_only():
    text = " ".join(path.read_text(encoding="utf-8") for path in ACTIVE).lower()
    runtime_text = " ".join(path.read_text(encoding="utf-8") for path in RUNTIME).lower()
    obsolete_names = [
        "".join(("g", "cm deck")),
        "".join(("g", "cm-decky")),
        "".join(("g", "cm-deck")),
        "".join(("game-", "change-deck")),
    ]
    assert not any(name in text for name in obsolete_names)
    assert "gcm_info" not in runtime_text
    assert "legacy_untracked" not in runtime_text
    assert "legacy_trainer_untracked" not in runtime_text
    assert "legacytraineruntracked" not in runtime_text
    assert "0.1.x" not in runtime_text
    assert ".gcm-install-" not in runtime_text
    assert "gc deck" in text
    assert "game-cheats-deck" in text
