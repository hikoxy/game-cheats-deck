from __future__ import annotations

import argparse
import json
import shutil
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ZIP_TIMESTAMP = (2020, 1, 1, 0, 0, 0)
ZIP_FILE_MODE = 0o100644
TEXT_RELEASE_SUFFIXES = {".js", ".json", ".md", ".py"}
TEXT_RELEASE_NAMES = {"LICENSE", "NOTICE"}


def copy_tree_without_cache(source: Path, destination: Path) -> None:
    ignore = shutil.ignore_patterns("__pycache__", "*.pyc", "*.pyo")
    shutil.copytree(source, destination, ignore=ignore)


def release_payload(path: Path) -> bytes:
    payload = path.read_bytes()
    if path.suffix.lower() in TEXT_RELEASE_SUFFIXES or path.name in TEXT_RELEASE_NAMES:
        text = payload.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
        return text.encode("utf-8")
    return payload


def write_zip(source_dir: Path, zip_path: Path) -> None:
    if zip_path.exists():
        zip_path.unlink()
    with zipfile.ZipFile(
        zip_path,
        "w",
        compression=zipfile.ZIP_DEFLATED,
        compresslevel=9,
    ) as archive:
        for path in sorted(source_dir.rglob("*"), key=lambda item: item.relative_to(source_dir).as_posix()):
            if path.is_dir():
                continue
            info = zipfile.ZipInfo(path.relative_to(source_dir).as_posix(), ZIP_TIMESTAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.create_system = 3
            info.external_attr = ZIP_FILE_MODE << 16
            archive.writestr(info, release_payload(path), compresslevel=9)


def package_decky(root: Path = ROOT) -> Path:
    package = json.loads((root / "package.json").read_text(encoding="utf-8"))
    plugin_name = package["name"]
    version = package["version"]
    release_dir = root / "release"
    stage_root = release_dir / "stage"
    stage_plugin = stage_root / plugin_name
    zip_name = f"{plugin_name}-v{version}.zip"
    zip_path = release_dir / zip_name

    if stage_root.exists():
        shutil.rmtree(stage_root)
    stage_plugin.mkdir(parents=True)
    (stage_plugin / "dist").mkdir()

    shutil.copy2(root / "plugin.json", stage_plugin / "plugin.json")
    shutil.copy2(root / "package.json", stage_plugin / "package.json")
    shutil.copy2(root / "README.md", stage_plugin / "README.md")
    shutil.copy2(root / "LICENSE", stage_plugin / "LICENSE")
    shutil.copy2(root / "NOTICE", stage_plugin / "NOTICE")
    shutil.copy2(root / "backend" / "main.py", stage_plugin / "main.py")
    shutil.copy2(root / "dist" / "index.js", stage_plugin / "dist" / "index.js")
    shutil.copy2(
        root / "game_cheats_deck_config.example.json",
        stage_plugin / "game_cheats_deck_config.example.json",
    )
    copy_tree_without_cache(
        root / "backend" / "game_cheats_deck",
        stage_plugin / "game_cheats_deck",
    )
    shutil.copy2(
        root / "data" / "title-translations.json",
        stage_plugin / "game_cheats_deck" / "title-translations.json",
    )

    release_dir.mkdir(exist_ok=True)
    write_zip(stage_root, zip_path)
    shutil.rmtree(stage_root)
    return zip_path


def main() -> None:
    argparse.ArgumentParser(description="Create a Decky installable zip.").parse_args()
    print(package_decky())


if __name__ == "__main__":
    main()
