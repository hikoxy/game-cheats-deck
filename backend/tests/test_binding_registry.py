from __future__ import annotations

import json
from pathlib import Path

import pytest

from game_cheats_deck.binding_registry import BindingRegistry, BindingRegistryError
from game_cheats_deck.backend import GameCheatsDeckBackend


def trainer_path(data_dir: Path, name: str = "trainer.exe") -> str:
    path = data_dir / "trainers" / "elden-ring" / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"MZ")
    return str(path)


def test_record_binding_persists_and_replaces_one_appid_atomically(tmp_path, monkeypatch):
    data_dir = tmp_path / "data"
    registry = BindingRegistry(data_dir)
    first_path = trainer_path(data_dir, "first.exe")
    second_path = trainer_path(data_dir, "second.exe")
    replacements: list[tuple[Path, Path]] = []

    from game_cheats_deck import binding_registry as module

    real_replace = module.os.replace

    def capture_replace(source, destination):
        replacements.append((Path(source), Path(destination)))
        real_replace(source, destination)

    monkeypatch.setattr(module.os, "replace", capture_replace)

    registry.record(570, "first", first_path, "2026-07-12T01:00:00+00:00")
    registry.record(570, "second", second_path, "2026-07-12T02:00:00+00:00")

    assert registry.list() == [
        {
            "appid": 570,
            "trainer_id": "second",
            "trainer_path": second_path,
            "bound_at": "2026-07-12T02:00:00+00:00",
        }
    ]
    assert len(replacements) == 3
    assert all(source != destination for source, destination in replacements)
    assert all(destination == registry.path for _, destination in replacements)
    assert all(source.name.startswith(".game-cheats-deck-bindings-") for source, _ in replacements)


@pytest.mark.parametrize(
    "payload",
    [
        "not json",
        json.dumps({"appid": 570}),
        json.dumps([{"appid": "570", "trainer_id": "x", "trainer_path": "/tmp/evil", "bound_at": "now"}]),
    ],
)
def test_corrupt_or_unsafe_registry_raises_specific_error(tmp_path, payload):
    registry = BindingRegistry(tmp_path / "data")
    registry.path.parent.mkdir(parents=True, exist_ok=True)
    registry.path.write_text(payload, encoding="utf-8")

    with pytest.raises(BindingRegistryError, match="invalid binding registry"):
        registry.list()


def test_missing_registry_without_trainers_seeds_clean_versioned_state(tmp_path):
    registry = BindingRegistry(tmp_path / "data")

    assert registry.list() == []
    assert json.loads(registry.path.read_text(encoding="utf-8")) == {
        "version": 1,
        "records": [],
        "trainers": {},
    }


def test_missing_registry_with_current_trainer_metadata_seeds_untracked_state(tmp_path):
    data_dir = tmp_path / "data"
    trainer_dir = data_dir / "trainers" / "existing"
    trainer_dir.mkdir(parents=True)
    (trainer_dir / "trainer_info.json").write_text(json.dumps({"id": "existing"}), encoding="utf-8")
    registry = BindingRegistry(data_dir)

    assert registry.list() == []
    assert registry.is_trainer_safely_tracked("existing") is False
    state = json.loads(registry.path.read_text(encoding="utf-8"))
    assert state["version"] == 1
    assert state["trainers"] == {"existing": {"untracked": True}}


def test_recording_one_binding_does_not_clear_untracked_installation(tmp_path):
    data_dir = tmp_path / "data"
    path = trainer_path(data_dir)
    (Path(path).parent / "trainer_info.json").write_text(json.dumps({"id": "trainer"}), encoding="utf-8")
    registry = BindingRegistry(data_dir)

    registry.record(570, "trainer", path, "now")

    assert registry.is_trainer_safely_tracked("trainer") is False


def test_unversioned_registry_list_is_rejected_without_migration(tmp_path):
    data_dir = tmp_path / "data"
    path = trainer_path(data_dir)
    (Path(path).parent / "trainer_info.json").write_text(json.dumps({"id": "trainer"}), encoding="utf-8")
    registry = BindingRegistry(data_dir)
    legacy_record = {
        "appid": 570,
        "trainer_id": "trainer",
        "trainer_path": path,
        "bound_at": "2026-07-12T00:00:00+00:00",
    }
    registry.path.parent.mkdir(parents=True, exist_ok=True)
    registry.path.write_text(json.dumps([legacy_record]), encoding="utf-8")

    with pytest.raises(BindingRegistryError, match="invalid schema"):
        registry.list()

    assert json.loads(registry.path.read_text(encoding="utf-8")) == [legacy_record]


def test_new_trainer_after_initialization_is_safely_tracked(tmp_path):
    data_dir = tmp_path / "data"
    registry = BindingRegistry(data_dir)
    assert registry.list() == []

    path = trainer_path(data_dir)
    registry.register_new_trainer("trainer")
    registry.record(570, "trainer", path, "now")

    assert registry.is_trainer_safely_tracked("trainer") is True
    assert json.loads(registry.path.read_text(encoding="utf-8"))["trainers"] == {
        "trainer": {"untracked": False}
    }


def test_duplicate_appids_raise_and_block_registry_mutation(tmp_path):
    data_dir = tmp_path / "data"
    path = trainer_path(data_dir)
    registry = BindingRegistry(data_dir)
    record = {"appid": 570, "trainer_id": "trainer", "trainer_path": path, "bound_at": "now"}
    registry.path.write_text(
        json.dumps({"version": 1, "records": [record, record], "trainers": {}}),
        encoding="utf-8",
    )

    with pytest.raises(BindingRegistryError, match="duplicate appid"):
        registry.forget(570)


def test_forget_removes_only_requested_appid(tmp_path):
    data_dir = tmp_path / "data"
    registry = BindingRegistry(data_dir)
    path = trainer_path(data_dir)
    registry.record(570, "trainer", path, "one")
    registry.record(730, "trainer", path, "two")

    registry.forget(570)

    assert [record["appid"] for record in registry.list()] == [730]


class EmptyMirror:
    def fling_index(self):
        return {"entries": []}

    def fling_download_url(self, entry):
        raise AssertionError("not used")


def test_backend_exposes_list_record_and_forget_binding_operations(tmp_path):
    data_dir = tmp_path / "data"
    path = trainer_path(data_dir)
    backend = GameCheatsDeckBackend(data_dir, EmptyMirror())

    backend.record_binding(570, "trainer", path)
    records = backend.list_bindings()

    assert records[0]["appid"] == 570
    assert records[0]["trainer_id"] == "trainer"
    assert records[0]["trainer_path"] == path
    assert records[0]["bound_at"].endswith("+00:00")

    backend.forget_binding(570)
    assert backend.list_bindings() == []


def test_backend_exposes_fail_closed_current_installation_tracking_status(tmp_path):
    data_dir = tmp_path / "data"
    installed_path = Path(trainer_path(data_dir))
    (installed_path.parent / "trainer_info.json").write_text(json.dumps({"id": "trainer"}), encoding="utf-8")
    backend = GameCheatsDeckBackend(data_dir, EmptyMirror())

    assert backend.is_trainer_safely_tracked("trainer") is False
