import hashlib
import json
import shutil
import stat
import subprocess
import zipfile
from pathlib import Path

import pytest

from game_cheats_deck.backend import GameCheatsDeckBackend
from game_cheats_deck.launch_options import bind_trainer_launch_options


class FakeMirrorClient:
    def __init__(self, entries, downloads, fling_entries=None, fling_index=None, fling_index_error=None):
        self.entries = entries
        self.downloads = downloads
        self.fling_entries = fling_entries or []
        self.fling_index_payload = fling_index or {"fetched_at": "2026-07-01T00:00:00.000Z", "entries": self.fling_entries}
        self.fling_index_error = fling_index_error
        self.fling_index_calls = []

    def fling_download_url(self, entry):
        return self.downloads[entry["id"]]

    def fling_index(self):
        self.fling_index_calls.append(None)
        if self.fling_index_error:
            raise self.fling_index_error
        return self.fling_index_payload


class FakeDownloadResponse:
    def __init__(self, chunks, *, url="https://flingtrainer.com/payload.zip", content_length=None):
        self.chunks = iter(chunks)
        self.url = url
        self.headers = {} if content_length is None else {"Content-Length": str(content_length)}

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, traceback):
        return False

    def geturl(self):
        return self.url

    def read(self, size=-1):
        return next(self.chunks, b"")


def test_search_populates_local_cache_from_public_fling_index(tmp_path):
    mirror = FakeMirrorClient(
        [{"id": "private-er", "game_name": "Elden Ring", "trainer_name": "Elden Ring Trainer"}],
        {},
        [
            {
                "id": "fling-main-elden-ring-nightreign-trainer",
                "game_name": "Elden Ring Nightreign",
                "trainer_name": "Elden Ring Nightreign Trainer",
                "origin": "fling_main",
                "live": True,
            }
        ],
    )
    backend = GameCheatsDeckBackend(
        data_dir=tmp_path,
        mirror=mirror,
    )

    assert [entry["id"] for entry in backend.search("elden")] == [
        "fling-main-elden-ring-nightreign-trainer"
    ]
    assert mirror.fling_index_calls == [None]
    assert (tmp_path / "fling_index.json").exists()


def test_search_supports_chinese_query_after_public_index_fetch(tmp_path):
    mirror = FakeMirrorClient(
        [{"id": "private-black-myth", "game_name": "Black Myth: Wukong", "trainer_name": "Black Myth: Wukong Trainer"}],
        {},
        [
            {
                "id": "fling-main-black-myth-wukong-trainer",
                "game_name": "Black Myth: Wukong",
                "trainer_name": "Black Myth: Wukong Trainer",
                "origin": "fling_main",
                "live": True,
                "custom_name_zh": "黑猴",
            }
        ],
    )
    backend = GameCheatsDeckBackend(
        data_dir=tmp_path,
        mirror=mirror,
    )

    assert backend.search("黑猴")[0]["id"] == "fling-main-black-myth-wukong-trainer"
    assert mirror.fling_index_calls == [None]


def test_search_uses_local_fling_index_without_live_call(tmp_path):
    mirror = FakeMirrorClient([], {}, fling_entries=[])
    backend = GameCheatsDeckBackend(data_dir=tmp_path, mirror=mirror)
    (tmp_path / "fling_index.json").write_text(
        json.dumps(
            {
                "fetched_at": "2026-07-01T00:00:00.000Z",
                "entries": [
                    {
                        "id": "fling-main-black-myth-wukong-trainer",
                        "game_name": "Black Myth: Wukong",
                        "trainer_name": "Black Myth: Wukong Trainer",
                        "origin": "fling_main",
                        "custom_name_zh": "黑猴",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    assert backend.search("黑猴")[0]["id"] == "fling-main-black-myth-wukong-trainer"
    assert mirror.fling_index_calls == []


def test_search_local_fling_index_ignores_steam_title_symbols(tmp_path):
    mirror = FakeMirrorClient([], {}, fling_entries=[])
    backend = GameCheatsDeckBackend(data_dir=tmp_path, mirror=mirror)
    (tmp_path / "fling_index.json").write_text(
        json.dumps(
            {
                "fetched_at": "2026-07-01T00:00:00.000Z",
                "entries": [
                    {
                        "id": "fling-archive-dark-souls-ii-scholar-of-the-first-sin",
                        "game_name": "Dark Souls II Scholar of the First Sin",
                        "trainer_name": "Dark Souls II Scholar of the First Sin Trainer",
                        "origin": "fling_archive",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    results = backend.search("DARK SOULS™ II: Scholar of the First Sin")

    assert [entry["id"] for entry in results] == [
        "fling-archive-dark-souls-ii-scholar-of-the-first-sin"
    ]
    assert mirror.fling_index_calls == []


def test_search_local_fling_index_matches_chinese_title_translation(tmp_path):
    mirror = FakeMirrorClient([], {}, fling_entries=[])
    translations_path = tmp_path / "title-translations.json"
    translations_path.write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "en": "Mafia: Definitive Edition",
                        "zh": "四海兄弟：最终版",
                        "aliases": [],
                        "pinyin": [],
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    backend = GameCheatsDeckBackend(
        data_dir=tmp_path,
        mirror=mirror,
        title_translations_path=translations_path,
    )
    (tmp_path / "fling_index.json").write_text(
        json.dumps(
            {
                "fetched_at": "2026-07-01T00:00:00.000Z",
                "entries": [
                    {
                        "id": "fling-main-mafia-definitive-edition-trainer",
                        "game_name": "Mafia: Definitive Edition",
                        "trainer_name": "Mafia: Definitive Edition Trainer",
                        "origin": "fling_main",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    results = backend.search("四海兄弟 最终版")

    assert [entry["id"] for entry in results] == [
        "fling-main-mafia-definitive-edition-trainer"
    ]
    assert mirror.fling_index_calls == []


def test_search_with_candidates_keeps_exact_results_and_skips_fuzzy_lookup(tmp_path, monkeypatch):
    mirror = FakeMirrorClient([], {}, fling_entries=[])
    translations_path = tmp_path / "title-translations.json"
    translations_path.write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "en": "Star Quest",
                        "zh": "星际远征",
                        "aliases": [],
                        "pinyin": [],
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    backend = GameCheatsDeckBackend(tmp_path, mirror, title_translations_path=translations_path)
    (tmp_path / "fling_index.json").write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "id": "star-quest",
                        "game_name": "Star Quest",
                        "trainer_name": "Star Quest Trainer",
                        "origin": "fling_main",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        backend,
        "fuzzy_candidates",
        lambda _query: pytest.fail("fuzzy lookup should not run"),
        raising=False,
    )

    outcome = backend.search_with_candidates("星际远征")

    assert [entry["id"] for entry in outcome["results"]] == ["star-quest"]
    assert outcome["candidates"] == []
    assert mirror.fling_index_calls == []


def test_fuzzy_candidates_rank_local_translation_terms_without_network(tmp_path):
    mirror = FakeMirrorClient([], {}, fling_entries=[])
    translations_path = tmp_path / "title-translations.json"
    translations_path.write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "en": "Star Quest",
                        "zh": "星际远征",
                        "aliases": [],
                        "pinyin": ["xingjiyuanzheng"],
                    },
                    {
                        "en": "Star Voyage",
                        "zh": "星际远航",
                        "aliases": [],
                        "pinyin": [],
                    },
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    backend = GameCheatsDeckBackend(tmp_path, mirror, title_translations_path=translations_path)
    (tmp_path / "fling_index.json").write_text(
        json.dumps(
            {
                "entries": [
                    {"id": "star-quest", "game_name": "Star Quest", "trainer_name": "Star Quest Trainer", "origin": "fling_main"},
                    {"id": "star-voyage", "game_name": "Star Voyage", "trainer_name": "Star Voyage Trainer", "origin": "fling_main"},
                ]
            }
        ),
        encoding="utf-8",
    )

    candidates = backend.fuzzy_candidates("xingjiyuanzhen")

    assert [entry["id"] for entry in candidates] == ["star-quest"]
    assert candidates[0]["match_score"] > 0.8
    assert mirror.fling_index_calls == []


def test_fuzzy_candidates_reject_conflicting_series_numbers(tmp_path):
    mirror = FakeMirrorClient([], {}, fling_entries=[])
    translations_path = tmp_path / "title-translations.json"
    translations_path.write_text(
        json.dumps(
            {"entries": [{"en": "Galaxy Fighter 2", "zh": "银河战士2", "aliases": [], "pinyin": []}]},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    backend = GameCheatsDeckBackend(tmp_path, mirror, title_translations_path=translations_path)
    (tmp_path / "fling_index.json").write_text(
        json.dumps(
            {
                "entries": [
                    {"id": "galaxy", "game_name": "Galaxy Fighter", "trainer_name": "Galaxy Fighter Trainer", "origin": "fling_main"},
                    {"id": "galaxy-2", "game_name": "Galaxy Fighter 2", "trainer_name": "Galaxy Fighter 2 Trainer", "origin": "fling_main"},
                ]
            }
        ),
        encoding="utf-8",
    )

    assert backend.fuzzy_candidates("银河战士一") == []
    assert mirror.fling_index_calls == []


def test_search_with_candidates_reuses_compiled_local_index(tmp_path, monkeypatch):
    mirror = FakeMirrorClient([], {}, fling_entries=[])
    translations_path = tmp_path / "title-translations.json"
    translations_path.write_text(
        json.dumps(
            {"entries": [{"en": "Star Quest", "zh": "星际远征", "aliases": [], "pinyin": []}]},
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    backend = GameCheatsDeckBackend(tmp_path, mirror, title_translations_path=translations_path)
    (tmp_path / "fling_index.json").write_text(
        json.dumps(
            {
                "entries": [
                    {"id": "star-quest", "game_name": "Star Quest", "trainer_name": "Star Quest Trainer", "origin": "fling_main"}
                ]
            }
        ),
        encoding="utf-8",
    )
    read_translations = backend._read_title_translations
    translation_reads = 0

    def count_translation_reads():
        nonlocal translation_reads
        translation_reads += 1
        return read_translations()

    monkeypatch.setattr(backend, "_read_title_translations", count_translation_reads)

    assert backend.search_with_candidates("星际远征")["results"]
    assert backend.search_with_candidates("星际远征队")["candidates"]
    assert translation_reads == 1


def test_search_prefers_exact_title_over_longer_title_substrings(tmp_path):
    mirror = FakeMirrorClient([], {}, fling_entries=[])
    backend = GameCheatsDeckBackend(data_dir=tmp_path, mirror=mirror)
    (tmp_path / "fling_index.json").write_text(
        json.dumps(
            {
                "entries": [
                    {"id": "star-quest", "game_name": "Star Quest", "trainer_name": "Star Quest Trainer"},
                    {"id": "star-quest-remastered", "game_name": "Star Quest Remastered", "trainer_name": "Star Quest Remastered Trainer"},
                ]
            }
        ),
        encoding="utf-8",
    )

    assert [entry["id"] for entry in backend.search("Star Quest")] == ["star-quest"]


def test_search_matches_title_acronyms_without_manual_aliases(tmp_path):
    mirror = FakeMirrorClient([], {}, fling_entries=[])
    backend = GameCheatsDeckBackend(data_dir=tmp_path, mirror=mirror)
    (tmp_path / "fling_index.json").write_text(
        json.dumps(
            {
                "entries": [
                    {"id": "nfs-heat", "game_name": "Need for Speed Heat", "trainer_name": "Need for Speed Heat Trainer"},
                    {"id": "nfs-unbound", "game_name": "Need for Speed Unbound", "trainer_name": "Need for Speed Unbound Trainer"},
                ]
            }
        ),
        encoding="utf-8",
    )

    assert [entry["id"] for entry in backend.search("NFSH")] == ["nfs-heat"]


def test_search_uses_whole_words_for_two_character_latin_queries(tmp_path):
    mirror = FakeMirrorClient([], {}, fling_entries=[])
    backend = GameCheatsDeckBackend(data_dir=tmp_path, mirror=mirror)
    (tmp_path / "fling_index.json").write_text(
        json.dumps(
            {
                "entries": [
                    {"id": "ai-limit", "game_name": "AI Limit", "trainer_name": "AI Limit Trainer"},
                    {"id": "train-sim", "game_name": "Train Simulator", "trainer_name": "Train Simulator Trainer"},
                ]
            }
        ),
        encoding="utf-8",
    )

    assert [entry["id"] for entry in backend.search("AI")] == ["ai-limit"]


def test_search_does_not_match_index_metadata(tmp_path):
    mirror = FakeMirrorClient([], {}, fling_entries=[])
    backend = GameCheatsDeckBackend(data_dir=tmp_path, mirror=mirror)
    (tmp_path / "fling_index.json").write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "id": "star-quest",
                        "game_name": "Star Quest",
                        "trainer_name": "Star Quest Trainer",
                        "origin": "fling_main",
                        "author": "FLiNG",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    assert backend.search("fling_main") == []


def test_search_matches_static_pinyin_aliases_for_regional_titles(tmp_path):
    mirror = FakeMirrorClient([], {}, fling_entries=[])
    translations_path = Path(__file__).resolve().parents[2] / "data" / "title-translations.json"
    backend = GameCheatsDeckBackend(tmp_path, mirror, title_translations_path=translations_path)
    (tmp_path / "fling_index.json").write_text(
        json.dumps(
            {
                "entries": [
                    {"id": "yakuza-kiwami", "game_name": "Yakuza Kiwami", "trainer_name": "Yakuza Kiwami Trainer"},
                    {"id": "yakuza-kiwami-2", "game_name": "Yakuza Kiwami 2", "trainer_name": "Yakuza Kiwami 2 Trainer"},
                    {"id": "yakuza-3", "game_name": "Yakuza 3 Remastered", "trainer_name": "Yakuza 3 Remastered Trainer"},
                    {"id": "like-a-dragon-gaiden", "game_name": "Like a Dragon Gaiden: The Man Who Erased His Name", "trainer_name": "Like a Dragon Gaiden Trainer"},
                ]
            }
        ),
        encoding="utf-8",
    )

    assert [entry["id"] for entry in backend.search("rulongji")] == ["yakuza-kiwami"]
    assert [entry["id"] for entry in backend.search("renzhongzhilongji2")] == ["yakuza-kiwami-2"]
    assert [entry["id"] for entry in backend.search("rulong3")] == ["yakuza-3"]


def test_search_local_fling_index_matches_dark_souls_one_variants(tmp_path):
    mirror = FakeMirrorClient([], {}, fling_entries=[])
    translations_path = Path(__file__).resolve().parents[2] / "data" / "title-translations.json"
    backend = GameCheatsDeckBackend(
        data_dir=tmp_path,
        mirror=mirror,
        title_translations_path=translations_path,
    )
    (tmp_path / "fling_index.json").write_text(
        json.dumps(
            {
                "fetched_at": "2026-07-01T00:00:00.000Z",
                "entries": [
                    {
                        "id": "fling-main-dark-souls-remastered-trainer",
                        "game_name": "Dark Souls: Remastered",
                        "trainer_name": "Dark Souls: Remastered Trainer",
                        "origin": "fling_main",
                    },
                    {
                        "id": "fling-archive-dark-souls-prepare-to-die-edition",
                        "game_name": "Dark Souls Prepare To Die Edition",
                        "trainer_name": "Dark Souls Prepare To Die Edition Trainer",
                        "origin": "fling_archive",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    results = backend.search("黑暗之魂1")

    assert [entry["id"] for entry in results] == [
        "fling-main-dark-souls-remastered-trainer",
        "fling-archive-dark-souls-prepare-to-die-edition",
    ]
    assert mirror.fling_index_calls == []


def test_search_results_and_typo_candidates_use_chinese_trainer_names_for_chinese_locale(tmp_path):
    mirror = FakeMirrorClient([], {}, fling_entries=[])
    translations_path = tmp_path / "title-translations.json"
    translations_path.write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "en": "Elden Ring",
                        "zh": "艾尔登法环",
                        "aliases": ["老头环"],
                        "pinyin": ["aierdengfahuan"],
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    backend = GameCheatsDeckBackend(tmp_path, mirror, title_translations_path=translations_path)
    (tmp_path / "fling_index.json").write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "id": "elden-ring",
                        "game_name": "Elden Ring",
                        "trainer_name": "Elden Ring Trainer",
                        "origin": "fling_main",
                        "author": "FLiNG",
                    }
                ]
            }
        ),
        encoding="utf-8",
    )

    exact = backend.search_with_candidates("Elden Ring", "zh-CN")
    typo = backend.search_with_candidates("Elden Rign", "zh-CN")
    english = backend.search_with_candidates("Elden Ring", "en")

    assert exact["results"][0]["trainer_name"] == "[FLiNG]《艾尔登法环》修改器"
    assert exact["results"][0]["original_trainer_name"] == "Elden Ring Trainer"
    assert exact["results"][0]["display_locale"] == "zh-CN"
    assert exact["candidates"] == []
    assert typo["results"] == []
    assert typo["candidates"][0]["trainer_name"] == "[FLiNG]《艾尔登法环》修改器"
    assert typo["candidates"][0]["original_trainer_name"] == "Elden Ring Trainer"
    assert english["results"][0]["trainer_name"] == "Elden Ring Trainer"
    assert "original_trainer_name" not in english["results"][0]


@pytest.mark.parametrize(
    ("query", "expected_id"),
    [
        ("人中之龙 极", "yakuza-kiwami"),
        ("人中之龍 極２", "yakuza-kiwami-2"),
        ("人中之龙 极３ / 人中之龙３外传 Dark Ties", "yakuza-kiwami-3"),
        ("人中之龙３", "yakuza-3-remastered"),
        ("人中之龍４ 繼承傳說者", "yakuza-4-remastered"),
        ("人中之龙7 光与暗的去向 国际版", "yakuza-like-a-dragon"),
        ("人中之龍 維新！ 極", "like-a-dragon-ishin"),
        ("人中之龙7外传 无名之龙", "like-a-dragon-gaiden"),
        ("人中之龍８", "like-a-dragon-infinite-wealth"),
        ("人中之龙８外传 Pirates in Hawaii", "like-a-dragon-pirate"),
    ],
)
def test_search_local_fling_index_matches_regional_yakuza_titles_exactly(tmp_path, query, expected_id):
    mirror = FakeMirrorClient([], {}, fling_entries=[])
    translations_path = Path(__file__).resolve().parents[2] / "data" / "title-translations.json"
    backend = GameCheatsDeckBackend(
        data_dir=tmp_path,
        mirror=mirror,
        title_translations_path=translations_path,
    )
    game_names = {
        "yakuza-kiwami": "Yakuza Kiwami",
        "yakuza-kiwami-2": "Yakuza Kiwami 2",
        "yakuza-kiwami-3": "Yakuza Kiwami 3 & Dark Ties",
        "yakuza-3-remastered": "Yakuza 3 Remastered",
        "yakuza-4-remastered": "Yakuza 4 Remastered",
        "yakuza-like-a-dragon": "Yakuza: Like a Dragon",
        "like-a-dragon-ishin": "Like a Dragon: Ishin!",
        "like-a-dragon-gaiden": "Like a Dragon Gaiden: The Man Who Erased His Name",
        "like-a-dragon-infinite-wealth": "Like a Dragon: Infinite Wealth",
        "like-a-dragon-pirate": "Like a Dragon: Pirate Yakuza in Hawaii",
    }
    entries = [
        {
            "id": entry_id,
            "game_name": game_name,
            "trainer_name": f"{game_name} Trainer",
            "origin": "fling_main",
        }
        for entry_id, game_name in game_names.items()
    ]
    (tmp_path / "fling_index.json").write_text(
        json.dumps({"fetched_at": "2026-07-17T00:00:00.000Z", "entries": entries}),
        encoding="utf-8",
    )

    results = backend.search(query)

    assert [entry["id"] for entry in results] == [expected_id]
    assert mirror.fling_index_calls == []


def test_search_local_fling_index_matches_chinese_title_with_roman_numeral(tmp_path):
    mirror = FakeMirrorClient([], {}, fling_entries=[])
    translations_path = tmp_path / "title-translations.json"
    translations_path.write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "en": "Mafia II: Definitive Edition",
                        "zh": "四海兄弟2：最终版",
                        "aliases": [],
                        "pinyin": [],
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    backend = GameCheatsDeckBackend(
        data_dir=tmp_path,
        mirror=mirror,
        title_translations_path=translations_path,
    )
    (tmp_path / "fling_index.json").write_text(
        json.dumps(
            {
                "fetched_at": "2026-07-01T00:00:00.000Z",
                "entries": [
                    {
                        "id": "fling-main-mafia-ii-definitive-edition-trainer",
                        "game_name": "Mafia II: Definitive Edition",
                        "trainer_name": "Mafia II: Definitive Edition Trainer",
                        "origin": "fling_main",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    results = backend.search("四海兄弟II 最终版")

    assert [entry["id"] for entry in results] == [
        "fling-main-mafia-ii-definitive-edition-trainer"
    ]
    assert mirror.fling_index_calls == []


def test_refresh_fling_index_writes_local_index(tmp_path):
    mirror = FakeMirrorClient(
        [],
        {},
        fling_index={
            "fetched_at": "2026-07-02T00:00:00.000Z",
            "entries": [
                {
                    "id": "fling-archive-alan-wake",
                    "game_name": "Alan Wake",
                    "trainer_name": "Alan Wake Trainer",
                    "origin": "fling_archive",
                }
            ],
        },
    )
    backend = GameCheatsDeckBackend(data_dir=tmp_path, mirror=mirror)

    result = backend.refresh_fling_index()

    assert result == {
        "ok": True,
        "cached": False,
        "entries": 1,
        "fetched_at": "2026-07-02T00:00:00.000Z",
    }
    assert mirror.fling_index_calls == [None]
    saved = json.loads((tmp_path / "fling_index.json").read_text(encoding="utf-8"))
    assert saved["entries"][0]["id"] == "fling-archive-alan-wake"


def test_ensure_fling_index_uses_existing_local_index_without_network(tmp_path):
    mirror = FakeMirrorClient([], {})
    backend = GameCheatsDeckBackend(data_dir=tmp_path, mirror=mirror)
    (tmp_path / "fling_index.json").write_text(
        json.dumps(
            {
                "fetched_at": "2026-07-01T00:00:00.000Z",
                "entries": [
                    {
                        "id": "fling-main-dark-souls-remastered-trainer",
                        "game_name": "Dark Souls: Remastered",
                        "trainer_name": "Dark Souls: Remastered Trainer",
                        "origin": "fling_main",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    result = backend.ensure_fling_index()

    assert result == {
        "ok": True,
        "cached": True,
        "entries": 1,
        "fetched_at": "2026-07-01T00:00:00.000Z",
    }
    assert mirror.fling_index_calls == []


def test_refresh_failure_keeps_existing_local_fling_index_searchable(tmp_path):
    mirror = FakeMirrorClient([], {}, fling_index_error=RuntimeError("FLiNG index failed: HTTP 503"))
    backend = GameCheatsDeckBackend(data_dir=tmp_path, mirror=mirror)
    (tmp_path / "fling_index.json").write_text(
        json.dumps(
            {
                "fetched_at": "2026-07-01T00:00:00.000Z",
                "entries": [
                    {
                        "id": "fling-main-dark-souls-remastered-trainer",
                        "game_name": "Dark Souls: Remastered",
                        "trainer_name": "Dark Souls: Remastered Trainer",
                        "origin": "fling_main",
                    }
                ],
            }
        ),
        encoding="utf-8",
    )

    result = backend.refresh_fling_index()

    assert result == {
        "ok": False,
        "cached": True,
        "entries": 1,
        "fetched_at": "2026-07-01T00:00:00.000Z",
        "error": "FLiNG index failed: HTTP 503",
    }
    assert backend.search("dark souls")[0]["id"] == "fling-main-dark-souls-remastered-trainer"


def test_list_trainers_includes_title_translation_aliases(tmp_path):
    translations_path = tmp_path / "title-translations.json"
    translations_path.write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "en": "Mafia II: Definitive Edition",
                        "zh": "四海兄弟2：最终版",
                        "aliases": ["四海兄弟II 最终版"],
                        "pinyin": [],
                    }
                ]
            }
        ),
        encoding="utf-8",
    )
    trainer_dir = tmp_path / "trainers" / "mafia-ii"
    trainer_dir.mkdir(parents=True)
    (trainer_dir / "trainer_info.json").write_text(
        json.dumps(
            {
                "id": "fling-main-mafia-ii-definitive-edition-trainer",
                "game_name": "Mafia II: Definitive Edition",
                "trainer_name": "Mafia II: Definitive Edition Trainer",
                "trainer_path": str(trainer_dir / "trainer.exe"),
            }
        ),
        encoding="utf-8",
    )
    backend = GameCheatsDeckBackend(tmp_path, FakeMirrorClient([], {}), title_translations_path=translations_path)

    trainers = backend.list_trainers()

    assert trainers[0]["game_aliases"] == ["Mafia II: Definitive Edition", "四海兄弟2：最终版", "四海兄弟II 最终版"]


@pytest.mark.parametrize(
    "url",
    [
        "file:///tmp/payload.zip",
        "http://flingtrainer.com/payload.zip",
        "https://flingtrainer.com.evil.example/payload.zip",
        "https://user:pass@flingtrainer.com/payload.zip",
        "https://flingtrainer.com:444/payload.zip",
    ],
)
def test_fetch_rejects_unsafe_official_looking_urls(monkeypatch, tmp_path, url):
    seen = []
    monkeypatch.setattr("game_cheats_deck.backend.urllib.request.urlopen", lambda *args, **kwargs: seen.append(args))
    destination = tmp_path / "payload.zip"

    with pytest.raises(ValueError, match="official HTTPS FLiNG URL"):
        GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))._fetch(url, destination)

    assert not destination.exists()
    assert seen == []


def test_fetch_rejects_redirect_to_non_official_host_and_removes_partial(monkeypatch, tmp_path):
    from email.message import Message
    from urllib.error import HTTPError

    headers = Message()
    headers["Location"] = "https://evil.example/payload.zip"
    monkeypatch.setattr(
        "game_cheats_deck.mirror._open_no_redirect",
        lambda request, timeout, **kwargs: (_ for _ in ()).throw(
            HTTPError(request.full_url, 302, "Found", headers, None)
        ),
    )
    destination = tmp_path / "payload.zip"

    with pytest.raises(ValueError, match="unsupported redirect URL"):
        GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))._fetch(
            "https://flingtrainer.com/payload.zip", destination
        )

    assert not destination.exists()


def test_fetch_never_requests_untrusted_redirect_hop(monkeypatch, tmp_path):
    from email.message import Message
    from urllib.error import HTTPError

    requested = []

    def fake_open(request, timeout, **kwargs):
        requested.append(request.full_url)
        headers = Message()
        headers["Location"] = "https://evil.example/payload.exe"
        raise HTTPError(request.full_url, 302, "Found", headers, None)

    monkeypatch.setattr("game_cheats_deck.mirror._open_no_redirect", fake_open)
    destination = tmp_path / "trainer.exe"

    with pytest.raises(ValueError, match="unsupported redirect URL"):
        GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))._fetch(
            "https://flingtrainer.com/start", destination
        )

    assert requested == ["https://flingtrainer.com/start"]
    assert not destination.exists()


def test_fetch_rejects_oversized_content_length_before_writing(monkeypatch, tmp_path):
    monkeypatch.setattr("game_cheats_deck.backend.MAX_DOWNLOAD_BYTES", 4, raising=False)
    response = FakeDownloadResponse([b"data"], content_length=5)
    monkeypatch.setattr("game_cheats_deck.mirror._open_no_redirect", lambda *args, **kwargs: response)
    destination = tmp_path / "payload.zip"

    with pytest.raises(ValueError, match="512 MiB limit"):
        GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))._fetch(
            "https://flingtrainer.com/payload.zip", destination
        )

    assert not destination.exists()


def test_fetch_rejects_streaming_overflow_and_removes_partial(monkeypatch, tmp_path):
    monkeypatch.setattr("game_cheats_deck.backend.MAX_DOWNLOAD_BYTES", 4, raising=False)
    response = FakeDownloadResponse([b"abc", b"def"])
    monkeypatch.setattr("game_cheats_deck.mirror._open_no_redirect", lambda *args, **kwargs: response)
    destination = tmp_path / "payload.zip"

    with pytest.raises(ValueError, match="512 MiB limit"):
        GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))._fetch(
            "https://flingtrainer.com/payload.zip", destination
        )

    assert not destination.exists()


@pytest.mark.parametrize("member_name", ["../escape.exe", "/absolute.exe", "C:/drive.exe", "\\\\server\\share\\evil.exe"])
def test_zip_rejects_unsafe_member_paths(tmp_path, member_name):
    payload = tmp_path / "payload.zip"
    with zipfile.ZipFile(payload, "w") as archive:
        archive.writestr(member_name, b"MZpayload")
    destination = tmp_path / "staging"
    destination.mkdir()

    with pytest.raises(ValueError, match="unsafe archive member path"):
        GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))._install_payload(payload, destination)

    assert not (tmp_path / "escape.exe").exists()


def test_zip_rejects_symlink_member(tmp_path):
    payload = tmp_path / "payload.zip"
    link = zipfile.ZipInfo("trainer-link.exe")
    link.create_system = 3
    link.external_attr = (stat.S_IFLNK | 0o777) << 16
    with zipfile.ZipFile(payload, "w") as archive:
        archive.writestr(link, "outside.exe")
    destination = tmp_path / "staging"
    destination.mkdir()

    with pytest.raises(ValueError, match="symlink or special file"):
        GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))._install_payload(payload, destination)


def test_zip_rejects_too_many_entries(monkeypatch, tmp_path):
    monkeypatch.setattr("game_cheats_deck.backend.MAX_ARCHIVE_MEMBERS", 1, raising=False)
    payload = tmp_path / "payload.zip"
    with zipfile.ZipFile(payload, "w") as archive:
        archive.writestr("one.exe", b"MZone")
        archive.writestr("two.txt", b"two")
    destination = tmp_path / "staging"
    destination.mkdir()

    with pytest.raises(ValueError, match="4096 member limit"):
        GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))._install_payload(payload, destination)


def test_zip_rejects_oversized_uncompressed_total(monkeypatch, tmp_path):
    monkeypatch.setattr("game_cheats_deck.backend.MAX_ARCHIVE_UNCOMPRESSED_BYTES", 4, raising=False)
    payload = tmp_path / "payload.zip"
    with zipfile.ZipFile(payload, "w") as archive:
        archive.writestr("trainer.exe", b"MZ123")
    destination = tmp_path / "staging"
    destination.mkdir()

    with pytest.raises(ValueError, match="2 GiB uncompressed limit"):
        GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))._install_payload(payload, destination)


def test_rar_rejects_unsafe_member_list_before_extraction(monkeypatch, tmp_path):
    payload = tmp_path / "payload.rar"
    payload.write_bytes(b"rar")
    destination = tmp_path / "staging"
    destination.mkdir()
    commands = []

    monkeypatch.setattr("game_cheats_deck.backend.shutil.which", lambda name: "/usr/bin/7z" if name == "7z" else None)

    def fake_run(command, check, stdout, stderr, env):
        commands.append(command)
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=b"----------\nPath = ../escape.exe\nSize = 4\nAttributes = A\n",
            stderr=b"",
        )

    monkeypatch.setattr("game_cheats_deck.backend.subprocess.run", fake_run)

    with pytest.raises(ValueError, match="unsafe archive member path"):
        GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))._extract_rar(payload, destination)

    assert commands == [["/usr/bin/7z", "l", "-slt", "--", str(payload)]]


def test_rar_rejects_symbolic_link_metadata_before_extraction(monkeypatch, tmp_path):
    payload = tmp_path / "payload.rar"
    payload.write_bytes(b"rar")
    destination = tmp_path / "staging"
    destination.mkdir()
    commands = []
    monkeypatch.setattr("game_cheats_deck.backend.shutil.which", lambda name: "/usr/bin/7z" if name == "7z" else None)

    def fake_run(command, check, stdout, stderr, env):
        commands.append(command)
        return subprocess.CompletedProcess(
            command,
            0,
            stdout=(
                b"----------\n"
                b"Path = trainer-link.exe\n"
                b"Size = 0\n"
                b"Attributes = L\n"
                b"Folder = -\n"
                b"Symbolic Link = ../../outside\n"
            ),
            stderr=b"",
        )

    monkeypatch.setattr("game_cheats_deck.backend.subprocess.run", fake_run)

    with pytest.raises(ValueError, match="link or special file"):
        GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))._extract_rar(payload, destination)

    assert commands == [["/usr/bin/7z", "l", "-slt", "--", str(payload)]]


def test_rar_subprocess_drops_decky_dynamic_loader_environment(monkeypatch, tmp_path):
    payload = tmp_path / "payload.rar"
    payload.write_bytes(b"rar")
    destination = tmp_path / "staging"
    destination.mkdir()
    environments = []

    monkeypatch.setenv("LD_LIBRARY_PATH", "/decky/incompatible-libs")
    monkeypatch.setenv("LD_PRELOAD", "/decky/incompatible-preload.so")
    monkeypatch.setenv("GC_DECK_TEST_MARKER", "preserved")
    monkeypatch.setattr("game_cheats_deck.backend.shutil.which", lambda name: "/usr/bin/7z" if name == "7z" else None)

    def fake_run(command, check, stdout, stderr, env):
        environments.append(env)
        if command[1] == "l":
            return subprocess.CompletedProcess(
                command,
                0,
                stdout=b"----------\nPath = trainer.exe\nSize = 4\nAttributes = A\nFolder = -\n",
                stderr=b"",
            )
        (destination / "trainer.exe").write_bytes(b"MZok")
        return subprocess.CompletedProcess(command, 0, stdout=b"", stderr=b"")

    monkeypatch.setattr("game_cheats_deck.backend.subprocess.run", fake_run)

    GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))._extract_rar(payload, destination)

    assert len(environments) == 2
    assert all("LD_LIBRARY_PATH" not in environment for environment in environments)
    assert all("LD_PRELOAD" not in environment for environment in environments)
    assert all(environment["GC_DECK_TEST_MARKER"] == "preserved" for environment in environments)


def test_rar_parser_accepts_trailing_empty_7z_metadata_value(tmp_path):
    backend = GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))
    listing = (
        b"----------\n"
        b"Path = trainer.exe\n"
        b"Folder = -\n"
        b"Size = 4\n"
        b"Attributes = A\n"
        b"Volume Index = \n"
    )

    assert backend._parse_rar_listing(listing, "7z-slt") == [
        {
            "Path": "trainer.exe",
            "Folder": "-",
            "Size": "4",
            "Attributes": "A",
            "Volume Index": "",
        }
    ]


@pytest.mark.parametrize(
    "listing",
    [
        b"----------\nPath = trainer.exe\nAttributes = A\nFolder = -\n",
        b"----------\nPath = trainer.exe\nSize = 4\nAttributes = A\n",
        b"----------\nPath = trainer.exe\nSize = 4\nFolder = -\n",
    ],
)
def test_rar_rejects_file_with_missing_size_or_type_metadata(monkeypatch, tmp_path, listing):
    payload = tmp_path / "payload.rar"
    payload.write_bytes(b"rar")
    destination = tmp_path / "staging"
    destination.mkdir()
    commands = []
    monkeypatch.setattr("game_cheats_deck.backend.shutil.which", lambda name: "/usr/bin/7z" if name == "7z" else None)

    def fake_run(command, check, stdout, stderr, env):
        commands.append(command)
        return subprocess.CompletedProcess(command, 0, stdout=listing, stderr=b"")

    monkeypatch.setattr("game_cheats_deck.backend.subprocess.run", fake_run)

    with pytest.raises(ValueError, match="unknown or unsafe"):
        GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))._extract_rar(payload, destination)

    assert commands == [["/usr/bin/7z", "l", "-slt", "--", str(payload)]]


def test_download_zip_extracts_trainer_and_writes_trainer_info(monkeypatch, tmp_path):
    zip_path = tmp_path / "source.zip"
    exe_bytes = b"trainer-binary"
    sha256 = hashlib.sha256(zip_path.read_bytes() if zip_path.exists() else b"").hexdigest()
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("nested/Game Trainer.exe", exe_bytes)
    sha256 = hashlib.sha256(zip_path.read_bytes()).hexdigest()

    backend = GameCheatsDeckBackend(
        data_dir=tmp_path / "data",
        mirror=FakeMirrorClient(
            [],
            {
                "er": {
                    "url": "https://archive.flingtrainer.com/source.zip",
                    "sha256": sha256,
                    "size": zip_path.stat().st_size,
                }
            },
        ),
    )
    monkeypatch.setattr(backend, "_fetch", lambda url, destination: destination.write_bytes(zip_path.read_bytes()))
    entry = {
        "id": "er",
        "game_name": "Elden Ring",
        "trainer_name": "Elden Ring Trainer",
        "origin": "fling",
        "version": "2026.06.30",
    }

    result = backend.download(entry)

    trainer_path = Path(result["trainer_path"])
    assert trainer_path.name == "Game Trainer.exe"
    assert trainer_path.read_bytes() == exe_bytes
    assert result["trainer_name"] == "Elden Ring Trainer"
    assert "original_trainer_name" not in result
    assert "display_locale" not in result
    info = json.loads((trainer_path.parent / "trainer_info.json").read_text(encoding="utf-8"))
    assert info["id"] == "er"
    assert info["version"] == "2026.06.30"


def test_download_chinese_locale_localizes_installed_name_and_directory_without_modifying_exe(
    monkeypatch,
    tmp_path,
):
    source = tmp_path / "source.zip"
    exe_bytes = b"MZtrainer-binary"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("nested/Elden Ring Trainer.exe", exe_bytes)
    translations_path = tmp_path / "title-translations.json"
    translations_path.write_text(
        json.dumps(
            {
                "entries": [
                    {
                        "en": "Elden Ring",
                        "zh": "艾尔登法环",
                        "aliases": ["老头环"],
                        "pinyin": ["aierdengfahuan"],
                    }
                ]
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    backend = GameCheatsDeckBackend(
        data_dir=tmp_path / "data",
        mirror=FakeMirrorClient([], {"er": {"url": "https://flingtrainer.com/source.zip"}}),
        title_translations_path=translations_path,
    )
    monkeypatch.setattr(backend, "_fetch", lambda url, destination: destination.write_bytes(source.read_bytes()))
    entry = {
        "id": "er",
        "game_name": "Elden Ring",
        "trainer_name": "[FLiNG]《艾尔登法环》修改器",
        "original_trainer_name": "Elden Ring Trainer",
        "display_locale": "zh-CN",
        "origin": "fling_main",
        "author": "FLiNG",
    }

    result = backend.download(entry, "zh-CN")

    expected_name = "[FLiNG]《艾尔登法环》修改器"
    trainer_path = Path(result["trainer_path"])
    trainer_root = backend.download_dir / expected_name
    assert result["trainer_name"] == expected_name
    assert result["original_trainer_name"] == "Elden Ring Trainer"
    assert result["display_locale"] == "zh-CN"
    assert trainer_path.read_bytes() == exe_bytes
    assert trainer_path.name == "Elden Ring Trainer.exe"
    assert trainer_path.is_relative_to(trainer_root)
    info = json.loads((trainer_root / "trainer_info.json").read_text(encoding="utf-8"))
    assert info["trainer_name"] == expected_name
    assert info["original_trainer_name"] == "Elden Ring Trainer"


def test_download_chinese_locale_uses_localized_origin_and_safe_translation_fallback(
    monkeypatch,
    tmp_path,
):
    source = tmp_path / "source.exe"
    source.write_bytes(b"MZtrainer-binary")
    translations_path = tmp_path / "title-translations.json"
    translations_path.write_text('{"entries": []}', encoding="utf-8")
    backend = GameCheatsDeckBackend(
        data_dir=tmp_path / "data",
        mirror=FakeMirrorClient([], {"unknown": {"url": "https://flingtrainer.com/source.exe"}}),
        title_translations_path=translations_path,
    )
    monkeypatch.setattr(backend, "_fetch", lambda url, destination: destination.write_bytes(source.read_bytes()))

    result = backend.download(
        {
            "id": "unknown",
            "game_name": "Unknown Game",
            "trainer_name": "Unknown Game Trainer",
            "origin": "fling_archive",
            "extension": ".exe",
        },
        "zh-CN",
    )

    assert result["trainer_name"] == "[风灵]《Unknown Game》修改器"
    assert Path(result["trainer_path"]).parent.name == "[风灵]《Unknown Game》修改器"


def test_download_fling_live_entry_uses_fling_resolver(monkeypatch, tmp_path):
    zip_path = tmp_path / "fling-live.zip"
    exe_bytes = b"trainer-binary"
    with zipfile.ZipFile(zip_path, "w") as zf:
        zf.writestr("FLiNG Trainer.exe", exe_bytes)

    backend = GameCheatsDeckBackend(
        data_dir=tmp_path / "data",
        mirror=FakeMirrorClient(
            [],
            {
                "fling-main-er": {
                    "url": "https://flingtrainer.com/fling-live.zip",
                    "source": "fling_official",
                }
            },
        ),
    )
    monkeypatch.setattr(backend, "_fetch", lambda url, destination: destination.write_bytes(zip_path.read_bytes()))

    result = backend.download(
        {
            "id": "fling-main-er",
            "game_name": "Elden Ring",
            "trainer_name": "Elden Ring Trainer",
            "origin": "fling_main",
            "url": "https://flingtrainer.com/trainer/elden-ring-trainer/",
            "extension": ".zip",
            "live": True,
        }
    )

    assert Path(result["trainer_path"]).read_bytes() == exe_bytes


def test_download_handles_fling_exe_payload_even_when_named_zip(monkeypatch, tmp_path):
    exe_payload = tmp_path / "fling-live.zip"
    exe_bytes = b"MZ\x90\x00trainer-binary"
    exe_payload.write_bytes(exe_bytes)

    backend = GameCheatsDeckBackend(
        data_dir=tmp_path / "data",
        mirror=FakeMirrorClient(
            [],
            {
                "fling-main-black-myth": {
                    "url": "https://flingtrainer.com/fling-live.zip",
                    "source": "fling_official",
                }
            },
        ),
    )
    monkeypatch.setattr(backend, "_fetch", lambda url, destination: destination.write_bytes(exe_payload.read_bytes()))

    result = backend.download(
        {
            "id": "fling-main-black-myth",
            "game_name": "Black Myth: Wukong",
            "trainer_name": "Black Myth: Wukong Trainer",
            "origin": "fling_main",
            "url": "https://flingtrainer.com/trainer/black-myth-wukong-trainer/",
            "extension": ".zip",
            "live": True,
        }
    )

    trainer_path = Path(result["trainer_path"])
    assert trainer_path.suffix == ".exe"
    assert trainer_path.read_bytes() == exe_bytes


def test_failed_install_preserves_existing_trainer_and_cleans_staging(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    trainer_dir = data_dir / "trainers" / "Elden Ring Trainer"
    trainer_dir.mkdir(parents=True)
    (trainer_dir / "old.exe").write_bytes(b"MZold")
    backend = GameCheatsDeckBackend(
        data_dir,
        FakeMirrorClient([], {"er": {"url": "https://flingtrainer.com/payload.zip"}}),
    )
    monkeypatch.setattr(backend, "_fetch", lambda url, destination: destination.write_bytes(b"not-a-zip"))

    with pytest.raises(ValueError, match="not a valid zip"):
        backend.download({"id": "er", "game_name": "Elden Ring", "trainer_name": "Elden Ring Trainer", "extension": ".zip"})

    assert (trainer_dir / "old.exe").read_bytes() == b"MZold"
    assert sorted(path.name for path in backend.download_dir.iterdir()) == ["Elden Ring Trainer"]


def test_successful_install_replaces_existing_trainer_without_backup(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    trainer_dir = data_dir / "trainers" / "Elden Ring Trainer"
    trainer_dir.mkdir(parents=True)
    (trainer_dir / "old.exe").write_bytes(b"MZold")
    source = tmp_path / "payload.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("new.exe", b"MZnew")
    backend = GameCheatsDeckBackend(
        data_dir,
        FakeMirrorClient([], {"er": {"url": "https://flingtrainer.com/payload.zip"}}),
    )
    monkeypatch.setattr(backend, "_fetch", lambda url, destination: destination.write_bytes(source.read_bytes()))

    result = backend.download({"id": "er", "game_name": "Elden Ring", "trainer_name": "Elden Ring Trainer", "extension": ".zip"})

    assert Path(result["trainer_path"]).read_bytes() == b"MZnew"
    assert not (trainer_dir / "old.exe").exists()
    assert sorted(path.name for path in backend.download_dir.iterdir()) == ["Elden Ring Trainer"]


def test_fresh_download_registry_failure_leaves_no_installed_trainer(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    source = tmp_path / "payload.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("new.exe", b"MZnew")
    backend = GameCheatsDeckBackend(
        data_dir,
        FakeMirrorClient([], {"er": {"url": "https://flingtrainer.com/payload.zip"}}),
    )
    monkeypatch.setattr(backend, "_fetch", lambda url, destination: destination.write_bytes(source.read_bytes()))
    monkeypatch.setattr(
        backend.binding_registry,
        "register_new_trainer",
        lambda trainer_id: (_ for _ in ()).throw(OSError("registry denied")),
    )

    with pytest.raises(OSError, match="registry denied"):
        backend.download({"id": "er", "game_name": "Elden Ring", "trainer_name": "Elden Ring Trainer", "extension": ".zip"})

    assert not (backend.download_dir / "Elden Ring Trainer").exists()
    assert list(backend.download_dir.glob(".game-cheats-deck-install-*")) == []


def test_replacement_download_registry_failure_restores_old_trainer(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    trainer_dir = data_dir / "trainers" / "Elden Ring Trainer"
    trainer_dir.mkdir(parents=True)
    (trainer_dir / "old.exe").write_bytes(b"MZold")
    (trainer_dir / "trainer_info.json").write_text(json.dumps({"id": "er"}), encoding="utf-8")
    source = tmp_path / "payload.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("new.exe", b"MZnew")
    backend = GameCheatsDeckBackend(
        data_dir,
        FakeMirrorClient([], {"er": {"url": "https://flingtrainer.com/payload.zip"}}),
    )
    monkeypatch.setattr(backend, "_fetch", lambda url, destination: destination.write_bytes(source.read_bytes()))
    monkeypatch.setattr(
        backend.binding_registry,
        "register_new_trainer",
        lambda trainer_id: (_ for _ in ()).throw(OSError("registry denied")),
    )

    with pytest.raises(OSError, match="registry denied"):
        backend.download({"id": "er", "game_name": "Elden Ring", "trainer_name": "Elden Ring Trainer", "extension": ".zip"})

    assert (trainer_dir / "old.exe").read_bytes() == b"MZold"
    assert not (trainer_dir / "new.exe").exists()
    assert sorted(path.name for path in backend.download_dir.iterdir()) == ["Elden Ring Trainer"]


def test_backup_cleanup_failure_does_not_report_success_and_restores_old_trainer(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    trainer_dir = data_dir / "trainers" / "Elden Ring Trainer"
    trainer_dir.mkdir(parents=True)
    (trainer_dir / "old.exe").write_bytes(b"MZold")
    source = tmp_path / "payload.zip"
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("new.exe", b"MZnew")
    backend = GameCheatsDeckBackend(
        data_dir,
        FakeMirrorClient([], {"er": {"url": "https://flingtrainer.com/payload.zip"}}),
    )
    monkeypatch.setattr(backend, "_fetch", lambda url, destination: destination.write_bytes(source.read_bytes()))
    real_rmtree = shutil.rmtree

    def fail_backup_cleanup(path, *args, **kwargs):
        if ".backup-" in Path(path).name:
            raise OSError("backup cleanup denied")
        return real_rmtree(path, *args, **kwargs)

    monkeypatch.setattr("game_cheats_deck.backend.shutil.rmtree", fail_backup_cleanup)

    with pytest.raises(RuntimeError, match="backup cleanup failed"):
        backend.download({"id": "er", "game_name": "Elden Ring", "trainer_name": "Elden Ring Trainer", "extension": ".zip"})

    assert (trainer_dir / "old.exe").read_bytes() == b"MZold"
    assert not (trainer_dir / "new.exe").exists()
    assert sorted(path.name for path in backend.download_dir.iterdir()) == ["Elden Ring Trainer"]


def test_staging_cleanup_failure_is_reported_and_old_trainer_is_untouched(monkeypatch, tmp_path):
    data_dir = tmp_path / "data"
    trainer_dir = data_dir / "trainers" / "Elden Ring Trainer"
    trainer_dir.mkdir(parents=True)
    (trainer_dir / "old.exe").write_bytes(b"MZold")
    backend = GameCheatsDeckBackend(
        data_dir,
        FakeMirrorClient([], {"er": {"url": "https://flingtrainer.com/payload.zip"}}),
    )
    monkeypatch.setattr(backend, "_fetch", lambda url, destination: destination.write_bytes(b"invalid"))
    real_rmtree = shutil.rmtree

    def fail_staging_cleanup(path, *args, **kwargs):
        if Path(path).name.startswith(".game-cheats-deck-install-"):
            raise OSError("staging cleanup denied")
        return real_rmtree(path, *args, **kwargs)

    monkeypatch.setattr("game_cheats_deck.backend.shutil.rmtree", fail_staging_cleanup)

    with pytest.raises(RuntimeError, match=r"staging cleanup failed.*\.game-cheats-deck-install-"):
        backend.download({"id": "er", "game_name": "Elden Ring", "trainer_name": "Elden Ring Trainer", "extension": ".zip"})

    assert (trainer_dir / "old.exe").read_bytes() == b"MZold"
    assert any(
        path.name.startswith(".game-cheats-deck-install-")
        for path in backend.download_dir.iterdir()
    )


def test_extract_rar_does_not_fall_back_to_unstructured_bsdtar_listing(monkeypatch, tmp_path):
    backend = GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))
    payload = tmp_path / "payload.rar"
    payload.write_bytes(b"rar")
    trainer_dir = tmp_path / "trainer"
    trainer_dir.mkdir()
    commands = []

    def fake_which(name):
        return {
            "7z": "/usr/bin/7z",
            "bsdtar": "/usr/bin/bsdtar",
        }.get(name)

    def fake_run(command, check, stdout, stderr, env):
        commands.append(command)
        raise subprocess.CalledProcessError(127, command, stderr=b"7z loader failed")

    monkeypatch.setattr("game_cheats_deck.backend.shutil.which", fake_which)
    monkeypatch.setattr("game_cheats_deck.backend.subprocess.run", fake_run)

    with pytest.raises(RuntimeError, match="7z loader failed"):
        backend._extract_rar(payload, trainer_dir)

    assert commands == [
        ["/usr/bin/7z", "l", "-slt", "--", str(payload)],
    ]


def test_extract_rar_reports_extractor_stderr_when_all_tools_fail(monkeypatch, tmp_path):
    backend = GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))
    payload = tmp_path / "payload.rar"
    payload.write_bytes(b"rar")
    trainer_dir = tmp_path / "trainer"
    trainer_dir.mkdir()

    def fake_which(name):
        return {
            "7z": "/usr/bin/7z",
            "bsdtar": "/usr/bin/bsdtar",
        }.get(name)

    def fake_run(command, check, stdout, stderr, env):
        raise subprocess.CalledProcessError(
            2,
            command,
            stderr=f"{Path(command[0]).name} failed".encode("utf-8"),
        )

    monkeypatch.setattr("game_cheats_deck.backend.shutil.which", fake_which)
    monkeypatch.setattr("game_cheats_deck.backend.subprocess.run", fake_run)

    with pytest.raises(RuntimeError) as excinfo:
        backend._extract_rar(payload, trainer_dir)

    message = str(excinfo.value)
    assert "RAR extraction failed" in message
    assert "7z failed" in message
    assert "bsdtar failed" not in message


def test_fetch_https_payload_uses_explicit_ssl_context_and_user_agent(monkeypatch, tmp_path):
    seen = {}
    ca_file = tmp_path / "ca-certificates.crt"
    ca_file.write_text("ca", encoding="utf-8")
    fake_context = object()

    class FakeResponse:
        def __enter__(self):
            return self

        def __exit__(self, exc_type, exc, traceback):
            return False

        headers = {}

        def geturl(self):
            return "https://flingtrainer.com/trainer.zip"

        def read(self, size=-1):
            if seen.get("read"):
                return b""
            seen["read"] = True
            return b"trainer-bytes"

    def fake_context_factory(cafile):
        seen["cafile"] = cafile
        return fake_context

    def capture_urlopen(request, timeout, context=None):
        seen["request"] = request
        seen["timeout"] = timeout
        seen["context"] = context
        return FakeResponse()

    monkeypatch.setattr("game_cheats_deck.mirror.DEFAULT_CA_BUNDLE_PATHS", (ca_file,))
    monkeypatch.setattr("game_cheats_deck.mirror.ssl.create_default_context", fake_context_factory)
    monkeypatch.setattr("game_cheats_deck.mirror._open_no_redirect", capture_urlopen)

    backend = GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))
    destination = tmp_path / "payload.zip"
    backend._fetch("https://flingtrainer.com/trainer.zip", destination)

    assert destination.read_bytes() == b"trainer-bytes"
    assert seen["cafile"] == str(ca_file)
    assert seen["context"] is fake_context
    assert seen["timeout"] == 60
    assert seen["request"].get_header("User-agent") == "Game-Cheats-Deck/0.1.3 (+SteamOS Decky)"


def test_delete_trainer_raises_when_directory_remains(monkeypatch, tmp_path):
    backend = GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))
    backend.binding_registry.list()
    trainer_dir = backend.download_dir / "trainer"
    trainer_dir.mkdir()
    (trainer_dir / "trainer_info.json").write_text(json.dumps({"id": "trainer"}), encoding="utf-8")
    backend.binding_registry.register_new_trainer("trainer")
    monkeypatch.setattr("game_cheats_deck.backend.shutil.rmtree", lambda path: None)

    with pytest.raises(RuntimeError, match="still exists"):
        backend.delete_trainer("trainer")

    assert backend.is_trainer_safely_tracked("trainer") is True


def test_delete_trainer_removes_safe_tracking_state(tmp_path):
    backend = GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))
    backend.binding_registry.list()
    trainer_dir = backend.download_dir / "trainer"
    trainer_dir.mkdir()
    (trainer_dir / "trainer.exe").write_bytes(b"MZ")
    (trainer_dir / "trainer_info.json").write_text(json.dumps({"id": "trainer"}), encoding="utf-8")
    backend.binding_registry.register_new_trainer("trainer")

    assert backend.is_trainer_safely_tracked("trainer") is True
    assert backend.delete_trainer("trainer") is True

    assert backend.is_trainer_safely_tracked("trainer") is False
    assert json.loads(backend.binding_registry.path.read_text(encoding="utf-8"))["trainers"] == {}


def test_delete_trainer_rejects_recorded_binding(tmp_path):
    backend = GameCheatsDeckBackend(tmp_path / "data", FakeMirrorClient([], {}))
    backend.binding_registry.list()
    trainer_dir = backend.download_dir / "trainer"
    trainer_dir.mkdir()
    trainer_path = trainer_dir / "trainer.exe"
    trainer_path.write_bytes(b"MZ")
    (trainer_dir / "trainer_info.json").write_text(json.dumps({"id": "trainer"}), encoding="utf-8")
    backend.binding_registry.register_new_trainer("trainer")
    backend.binding_registry.record(570, "trainer", str(trainer_path), "now")

    with pytest.raises(ValueError, match="recorded binding"):
        backend.delete_trainer("trainer")

    assert trainer_dir.exists()
    assert backend.is_trainer_safely_tracked("trainer") is True


def test_bind_launch_options_matches_cheatdeck_style():
    result = bind_trainer_launch_options(
        "%command%",
        "/home/deck/GC Deck Trainers/Elden Ring/Game Trainer.exe",
    )

    assert (
        result
        == "PROTON_REMOTE_DEBUG_CMD=\"'/home/deck/GC Deck Trainers/Elden Ring/Game Trainer.exe'\" PRESSURE_VESSEL_FILESYSTEMS_RW=\"/home/deck/GC Deck Trainers/Elden Ring\" %command%"
    )


def test_bind_launch_options_escapes_quotes_like_cheatdeck():
    result = bind_trainer_launch_options(
        "%command%",
        "/home/deck/trainers/Bob's \"Trainer\".exe",
    )

    assert (
        result
        == "PROTON_REMOTE_DEBUG_CMD=\"'/home/deck/trainers/Bob\\'s \\\"Trainer\\\".exe'\" PRESSURE_VESSEL_FILESYSTEMS_RW=\"/home/deck/trainers\" %command%"
    )


@pytest.mark.parametrize(
    ("trainer_path", "expected_command"),
    [
        (
            r'''/home/deck/trainers/Bob's/A\"B Trainer.exe''',
            r'''PROTON_REMOTE_DEBUG_CMD="'/home/deck/trainers/Bob\'s/A\\\"B Trainer.exe'"''',
        ),
        (
            r'''/home/deck/trainers/Bob's/A\\"B Trainer.exe''',
            r'''PROTON_REMOTE_DEBUG_CMD="'/home/deck/trainers/Bob\'s/A\\\\\"B Trainer.exe'"''',
        ),
        (
            r'''/home/deck/trainers/Bob's/A\\\"B Trainer.exe''',
            r'''PROTON_REMOTE_DEBUG_CMD="'/home/deck/trainers/Bob\'s/A\\\\\\\"B Trainer.exe'"''',
        ),
        (
            r'''/home/deck/trainers/A\'B Trainer.exe''',
            r'''PROTON_REMOTE_DEBUG_CMD="'/home/deck/trainers/A\\\'B Trainer.exe'"''',
        ),
        (
            r'''/home/deck/trainers/A\\'B Trainer.exe''',
            r'''PROTON_REMOTE_DEBUG_CMD="'/home/deck/trainers/A\\\\\'B Trainer.exe'"''',
        ),
        (
            r'''/home/deck/trainers/A\\\'B Trainer.exe''',
            r'''PROTON_REMOTE_DEBUG_CMD="'/home/deck/trainers/A\\\\\\\'B Trainer.exe'"''',
        ),
    ],
)
def test_bind_launch_options_has_reversible_backslash_quote_contract(trainer_path, expected_command):
    result = bind_trainer_launch_options("%command%", trainer_path)

    assert expected_command in result
    assert 'PRESSURE_VESSEL_FILESYSTEMS_RW="/home/deck/trainers' in result
