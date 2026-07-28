from __future__ import annotations

import os
import json
import asyncio
import sys
import time
import traceback
import re
from pathlib import Path
from typing import Any, Callable, TypeVar

PLUGIN_DIR = Path(__file__).resolve().parent
if str(PLUGIN_DIR) not in sys.path:
    sys.path.insert(0, str(PLUGIN_DIR))

import decky  # type: ignore

from game_cheats_deck.backend import GameCheatsDeckBackend
from game_cheats_deck.launch_options import bind_trainer_launch_options, unbind_trainer_launch_options
from game_cheats_deck.mirror import MirrorClient, MirrorConfig

T = TypeVar("T")
_BACKEND: GameCheatsDeckBackend | None = None
_BACKEND_CONFIG: MirrorConfig | None = None
_BACKEND_DATA_DIR: Path | None = None
DEFAULT_API_BASE_URL = "https://game-cheats-deck-api.378206901.workers.dev"


def _data_dir() -> Path:
    return Path(getattr(decky, "DECKY_PLUGIN_RUNTIME_DIR", Path.home() / ".game-cheats-deck"))


def _plugin_dir() -> Path:
    return PLUGIN_DIR


def _mirror_config() -> MirrorConfig:
    config_path = _plugin_dir() / "game_cheats_deck_config.json"
    file_config: dict[str, str] = {}
    if config_path.exists():
        try:
            raw_config = json.loads(config_path.read_text(encoding="utf-8"))
            if isinstance(raw_config, dict):
                file_config = {str(key): str(value) for key, value in raw_config.items()}
        except (OSError, json.JSONDecodeError):
            file_config = {}
    return MirrorConfig(
        base_url=os.environ.get("GAME_CHEATS_DECK_API_BASE_URL")
        or file_config.get("base_url", DEFAULT_API_BASE_URL),
    )


def _backend() -> GameCheatsDeckBackend:
    global _BACKEND, _BACKEND_CONFIG, _BACKEND_DATA_DIR
    config = _mirror_config()
    data_dir = _data_dir()
    if _BACKEND is None or _BACKEND_CONFIG != config or _BACKEND_DATA_DIR != data_dir:
        _BACKEND = GameCheatsDeckBackend(data_dir, MirrorClient(config))
        _BACKEND_CONFIG = config
        _BACKEND_DATA_DIR = data_dir
    return _BACKEND


def _logger() -> Any | None:
    return getattr(decky, "logger", None)


def _redact(value: str) -> str:
    redacted = re.sub(r"(?i)(authorization|token)=([^&\s]+)", r"\1=[redacted]", value)
    redacted = re.sub(r"(?i)[A-Za-z0-9._-]*token[A-Za-z0-9._-]*", "[redacted]", redacted)
    return redacted


def _result_summary(result: Any) -> str:
    if isinstance(result, list):
        return f"list[{len(result)}]"
    if isinstance(result, dict):
        safe_keys = sorted(key for key in result.keys() if "token" not in str(key).lower())
        return f"dict[{','.join(str(key) for key in safe_keys[:8])}]"
    return type(result).__name__


async def _logged_call(name: str, operation: Callable[[], T]) -> T:
    logger = _logger()
    started = time.monotonic()
    if logger:
        logger.info(f"GC Deck callable {name} started")
    try:
        result = operation()
        elapsed_ms = int((time.monotonic() - started) * 1000)
        if logger:
            logger.info(
                f"GC Deck callable {name} succeeded in {elapsed_ms}ms "
                f"result={_result_summary(result)}"
            )
        return result
    except Exception as exc:
        elapsed_ms = int((time.monotonic() - started) * 1000)
        if logger:
            trace = _redact("".join(traceback.format_exception(type(exc), exc, exc.__traceback__)))
            logger.error(
                f"GC Deck callable {name} failed in {elapsed_ms}ms "
                f"error_type={type(exc).__name__}\n{trace}"
            )
        raise


class Plugin:
    async def _main(self) -> None:
        self.loop = asyncio.get_event_loop()
        config = _mirror_config()
        logger = getattr(decky, "logger", None)
        if logger:
            logger.info(
                f"GC Deck backend started. base_url_configured={bool(config.base_url)}"
            )

    async def _unload(self) -> None:
        logger = _logger()
        if logger:
            logger.info("GC Deck backend unloaded.")

    async def diagnostics(self) -> dict[str, Any]:
        return await _logged_call("diagnostics", lambda: MirrorClient(_mirror_config()).diagnostics())

    async def search(self, query: str, locale: str = "en") -> list[dict[str, Any]]:
        return await _logged_call("search", lambda: _backend().search(query, locale))

    async def search_with_candidates(
        self,
        query: str,
        locale: str = "en",
    ) -> dict[str, list[dict[str, Any]]]:
        return await _logged_call(
            "search_with_candidates",
            lambda: _backend().search_with_candidates(query, locale),
        )

    async def ensure_fling_index(self) -> dict[str, Any]:
        return await _logged_call("ensure_fling_index", lambda: _backend().ensure_fling_index())

    async def refresh_fling_index(self) -> dict[str, Any]:
        return await _logged_call("refresh_fling_index", lambda: _backend().refresh_fling_index())

    async def download(self, entry: dict[str, Any], locale: str = "en") -> dict[str, Any]:
        return await _logged_call("download", lambda: _backend().download(entry, locale))

    async def list_trainers(self) -> list[dict[str, Any]]:
        return await _logged_call("list_trainers", lambda: _backend().list_trainers())

    async def delete_trainer(self, trainer_id: str) -> bool:
        return await _logged_call("delete_trainer", lambda: _backend().delete_trainer(trainer_id))

    async def bind_trainer_launch_options(self, appid: int, current_options: str, trainer_path: str) -> str:
        return await _logged_call(
            "bind_trainer_launch_options",
            lambda: _backend().bind_launch_options(appid, current_options, trainer_path),
        )

    async def unbind_trainer_launch_options(self, appid: int, current_options: str) -> str:
        return await _logged_call(
            "unbind_trainer_launch_options",
            lambda: _backend().unbind_launch_options(appid, current_options),
        )

    async def list_bindings(self) -> list[dict[str, Any]]:
        return await _logged_call("list_bindings", lambda: _backend().list_bindings())

    async def is_trainer_safely_tracked(self, trainer_id: str) -> bool:
        return await _logged_call(
            "is_trainer_safely_tracked",
            lambda: _backend().is_trainer_safely_tracked(trainer_id),
        )

    async def record_binding(self, appid: int, trainer_id: str, trainer_path: str) -> None:
        return await _logged_call(
            "record_binding",
            lambda: _backend().record_binding(appid, trainer_id, trainer_path),
        )

    async def forget_binding(self, appid: int) -> None:
        return await _logged_call("forget_binding", lambda: _backend().forget_binding(appid))
