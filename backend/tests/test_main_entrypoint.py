from __future__ import annotations

import importlib.util
import sys
import types
from pathlib import Path


def test_main_imports_plugin_package_when_cwd_is_not_plugin_dir(monkeypatch, tmp_path):
    root = Path(__file__).resolve().parents[2]
    backend_dir = root / "backend"
    main_path = backend_dir / "main.py"

    monkeypatch.chdir(tmp_path)
    monkeypatch.setitem(
        sys.modules,
        "decky",
        types.SimpleNamespace(
            DECKY_PLUGIN_RUNTIME_DIR=str(tmp_path / "runtime"),
            logger=types.SimpleNamespace(info=lambda *_args, **_kwargs: None),
        ),
    )
    monkeypatch.setattr(
        sys,
        "path",
        [entry for entry in sys.path if Path(entry or ".").resolve() != backend_dir],
    )
    sys.modules.pop("main", None)

    spec = importlib.util.spec_from_file_location("game_cheats_deck_main_entrypoint_test", main_path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)

    spec.loader.exec_module(module)

    assert hasattr(module, "Plugin")
