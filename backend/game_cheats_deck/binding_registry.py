from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any, TypedDict


REGISTRY_VERSION = 1


class BindingRegistryError(RuntimeError):
    pass


class BindingRecord(TypedDict):
    appid: int
    trainer_id: str
    trainer_path: str
    bound_at: str


class BindingRegistry:
    def __init__(self, data_dir: str | Path):
        self.data_dir = Path(data_dir)
        self.allowed_root = (self.data_dir / "trainers").resolve()
        self.path = self.data_dir / "bindings.json"

    def list(self) -> list[BindingRecord]:
        return self._read_state()["records"]

    def is_trainer_safely_tracked(self, trainer_id: str) -> bool:
        state = self._read_state()
        status = state["trainers"].get(trainer_id)
        return status is not None and status["untracked"] is False

    def register_new_trainer(self, trainer_id: str) -> None:
        if not trainer_id:
            raise ValueError("invalid trainer id")
        state = self._read_state()
        state["trainers"].setdefault(trainer_id, {"untracked": False})
        self._write_state(state)

    def forget_trainer(self, trainer_id: str) -> None:
        state = self._read_state()
        if any(record["trainer_id"] == trainer_id for record in state["records"]):
            raise ValueError("trainer still has a recorded binding")
        state["trainers"].pop(trainer_id, None)
        self._write_state(state)

    def snapshot(self) -> bytes:
        self._read_state()
        return self.path.read_bytes()

    def restore_snapshot(self, snapshot: bytes) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        fd, temporary_name = tempfile.mkstemp(
            prefix=".game-cheats-deck-bindings-restore-",
            suffix=".tmp",
            dir=self.data_dir,
        )
        temporary_path = Path(temporary_name)
        try:
            with os.fdopen(fd, "wb") as file:
                file.write(snapshot)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary_path, self.path)
        finally:
            temporary_path.unlink(missing_ok=True)

    def _read_state(self) -> dict[str, Any]:
        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            state = self._initial_state()
            self._write_state(state)
            return state
        except (OSError, json.JSONDecodeError) as exc:
            raise BindingRegistryError("invalid binding registry: unreadable or corrupt") from exc

        if not isinstance(payload, dict) or set(payload) != {"version", "records", "trainers"}:
            raise BindingRegistryError("invalid binding registry: invalid schema")
        if payload.get("version") != REGISTRY_VERSION:
            raise BindingRegistryError("invalid binding registry: unsupported version")

        records = self._validated_records(payload.get("records"))
        raw_trainers = payload.get("trainers")
        if not isinstance(raw_trainers, dict):
            raise BindingRegistryError("invalid binding registry: invalid trainer state")
        trainers: dict[str, dict[str, bool]] = {}
        for trainer_id, status in raw_trainers.items():
            if (
                not isinstance(trainer_id, str)
                or not trainer_id
                or not isinstance(status, dict)
                or set(status) != {"untracked"}
                or not isinstance(status.get("untracked"), bool)
            ):
                raise BindingRegistryError("invalid binding registry: invalid trainer state")
            trainers[trainer_id] = {"untracked": status["untracked"]}
        return {"version": REGISTRY_VERSION, "records": records, "trainers": trainers}

    def _initial_state(self) -> dict[str, Any]:
        return {
            "version": REGISTRY_VERSION,
            "records": [],
            "trainers": {
                trainer_id: {"untracked": True}
                for trainer_id in self._installed_trainer_ids()
            },
        }

    def _installed_trainer_ids(self) -> list[str]:
        trainer_ids: set[str] = set()
        for info_path in self.allowed_root.glob("*/trainer_info.json"):
            try:
                payload = json.loads(info_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            trainer_id = payload.get("id") if isinstance(payload, dict) else None
            if isinstance(trainer_id, str) and trainer_id:
                trainer_ids.add(trainer_id)
        return sorted(trainer_ids)

    def _validated_records(self, payload: object) -> list[BindingRecord]:
        if not isinstance(payload, list):
            raise BindingRegistryError("invalid binding registry: records must be a list")

        records: list[BindingRecord] = []
        for value in payload:
            record = self._validated_record(value)
            if record is None:
                raise BindingRegistryError("invalid binding registry: invalid record")
            records.append(record)
        appids = [record["appid"] for record in records]
        if len(appids) != len(set(appids)):
            raise BindingRegistryError("invalid binding registry: duplicate appid")
        return records

    def record(self, appid: int, trainer_id: str, trainer_path: str, bound_at: str) -> None:
        record = self._validated_record(
            {
                "appid": appid,
                "trainer_id": trainer_id,
                "trainer_path": trainer_path,
                "bound_at": bound_at,
            }
        )
        if record is None:
            raise ValueError("invalid binding record")
        state = self._read_state()
        records = [existing for existing in state["records"] if existing["appid"] != appid]
        records.append(record)
        records.sort(key=lambda existing: existing["appid"])
        state["records"] = records
        state["trainers"].setdefault(trainer_id, {"untracked": False})
        self._write_state(state)

    def forget(self, appid: int) -> None:
        state = self._read_state()
        state["records"] = [record for record in state["records"] if record["appid"] != appid]
        self._write_state(state)

    def _validated_record(self, value: object) -> BindingRecord | None:
        if not isinstance(value, dict) or set(value) != {"appid", "trainer_id", "trainer_path", "bound_at"}:
            return None
        appid = value.get("appid")
        trainer_id = value.get("trainer_id")
        trainer_path = value.get("trainer_path")
        bound_at = value.get("bound_at")
        if (
            isinstance(appid, bool)
            or not isinstance(appid, int)
            or appid <= 0
            or not isinstance(trainer_id, str)
            or not trainer_id
            or not isinstance(trainer_path, str)
            or not trainer_path
            or not isinstance(bound_at, str)
            or not bound_at
        ):
            return None
        try:
            resolved_path = Path(trainer_path).resolve()
            resolved_path.relative_to(self.allowed_root)
        except (OSError, ValueError):
            return None
        return {
            "appid": appid,
            "trainer_id": trainer_id,
            "trainer_path": str(resolved_path),
            "bound_at": bound_at,
        }

    def _write_state(self, state: dict[str, Any]) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        fd, temporary_name = tempfile.mkstemp(
            prefix=".game-cheats-deck-bindings-",
            suffix=".tmp",
            dir=self.data_dir,
        )
        temporary_path = Path(temporary_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as file:
                json.dump(state, file, ensure_ascii=False, indent=2)
                file.flush()
                os.fsync(file.fileno())
            os.replace(temporary_path, self.path)
        finally:
            temporary_path.unlink(missing_ok=True)
