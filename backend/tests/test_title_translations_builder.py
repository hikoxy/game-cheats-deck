import importlib.util
import json
from pathlib import Path


def load_builder():
    path = Path(__file__).parents[2] / "tools" / "build_title_translations.py"
    spec = importlib.util.spec_from_file_location("build_title_translations", path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def test_builder_dedupes_titles_and_imports_existing_gcm_translations(tmp_path):
    builder = load_builder()
    gcm_trainers = tmp_path / "gcm_trainers.json"
    gcm_trainers.write_text(
        json.dumps(
            [
                {"game_name": "Elden Ring"},
                {"game_name": "Elden Ring", "custom_name_zh": "物品编辑器"},
                {"game_name": "none", "custom_name_zh": "工具箱"},
            ]
        ),
        encoding="utf-8",
    )
    upstream_translations = tmp_path / "translations.json"
    upstream_translations.write_text(
        json.dumps([{"en_US": "Elden Ring", "zh_CN": "艾尔登法环"}]),
        encoding="utf-8",
    )

    result = builder.build_title_translations(
        gcm_trainers_paths=[gcm_trainers],
        upstream_translation_paths=[upstream_translations],
        extra_titles=[],
    )

    assert result == {
        "entries": [
            {
                "en": "Elden Ring",
                "zh": "艾尔登法环",
                "aliases": ["老头环", "法环"],
                "pinyin": ["aierdengfahuan", "laotouhuan", "fahuan"],
                "source": "gcm_translations+manual",
                "status": "verified",
            }
        ]
    }


def test_builder_keeps_untranslated_titles_as_reviewable_search_rows(tmp_path):
    builder = load_builder()
    gcm_trainers = tmp_path / "gcm_trainers.json"
    gcm_trainers.write_text(json.dumps([{"game_name": "Unknown Indie Game"}]), encoding="utf-8")

    result = builder.build_title_translations(
        gcm_trainers_paths=[gcm_trainers],
        upstream_translation_paths=[],
        extra_titles=[],
    )

    assert result["entries"] == [
        {
            "en": "Unknown Indie Game",
            "zh": "",
            "aliases": [],
            "pinyin": [],
            "source": "generated",
            "status": "needs_review",
        }
    ]


def test_builder_preserves_regional_yakuza_aliases(tmp_path):
    builder = load_builder()
    upstream_translations = tmp_path / "translations.json"
    upstream_translations.write_text(
        json.dumps(
            [
                {"en_US": "Yakuza Kiwami", "zh_CN": "如龙：极"},
                {"en_US": "Yakuza Kiwami 2", "zh_CN": "如龙：极2"},
            ],
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    result = builder.build_title_translations(
        gcm_trainers_paths=[],
        upstream_translation_paths=[upstream_translations],
        extra_titles=["Yakuza 0", "Yakuza Kiwami", "Yakuza Kiwami 2"],
    )
    entries = {entry["en"]: entry for entry in result["entries"]}

    assert "人中之龙0" in entries["Yakuza 0"]["aliases"]
    assert "人中之龍 極" in entries["Yakuza Kiwami"]["aliases"]
    assert "龍が如く 極２" in entries["Yakuza Kiwami 2"]["aliases"]
    assert "rulongji" in entries["Yakuza Kiwami"]["pinyin"]
    assert "renzhongzhilongji2" in entries["Yakuza Kiwami 2"]["pinyin"]
    assert all(entry["status"] == "verified" for entry in entries.values())


def test_builder_treats_steam_lookup_failures_as_reviewable_rows(tmp_path, monkeypatch):
    builder = load_builder()
    gcm_trainers = tmp_path / "gcm_trainers.json"
    gcm_trainers.write_text(json.dumps([{"game_name": "Network Fragile Game"}]), encoding="utf-8")

    def fail_lookup(title):
        raise TimeoutError(title)

    monkeypatch.setattr(builder, "steam_zh_for_title", fail_lookup)

    result = builder.build_title_translations(
        gcm_trainers_paths=[gcm_trainers],
        upstream_translation_paths=[],
        extra_titles=[],
        fetch_steam=True,
    )

    assert result["entries"][0]["en"] == "Network Fragile Game"
    assert result["entries"][0]["zh"] == ""
    assert result["entries"][0]["status"] == "needs_review"
