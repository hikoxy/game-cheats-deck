from __future__ import annotations

import argparse
import hashlib
import json
import re
import stat
import zipfile
from pathlib import Path, PurePosixPath


EXPECTED_ROOT = "game-cheats-deck"
EXPECTED_VERSION = "0.1.1"
REQUIRED_RELEASE_FILES = {
    f"{EXPECTED_ROOT}/LICENSE",
    f"{EXPECTED_ROOT}/NOTICE",
    f"{EXPECTED_ROOT}/README.md",
    f"{EXPECTED_ROOT}/package.json",
    f"{EXPECTED_ROOT}/plugin.json",
}
REQUIRED_RUNTIME_FILES = {
    f"{EXPECTED_ROOT}/dist/index.js",
    f"{EXPECTED_ROOT}/main.py",
    f"{EXPECTED_ROOT}/game_cheats_deck/__init__.py",
    f"{EXPECTED_ROOT}/game_cheats_deck/backend.py",
    f"{EXPECTED_ROOT}/game_cheats_deck/binding_registry.py",
    f"{EXPECTED_ROOT}/game_cheats_deck/launch_options.py",
    f"{EXPECTED_ROOT}/game_cheats_deck/mirror.py",
    f"{EXPECTED_ROOT}/game_cheats_deck/title-translations.json",
    f"{EXPECTED_ROOT}/game_cheats_deck_config.example.json",
}
TRAINER_SUFFIXES = {".exe", ".rar", ".zip", ".7z", ".ct", ".cetrainer"}
VCS_OR_DEPLOYMENT_PARTS = {".git", ".github", ".deployment", ".wrangler", ".decky"}
CACHE_PARTS = {"__pycache__", ".pytest_cache", ".vite", "node_modules"}
SECRET_MARKERS = {"authorization", "credential", "password", "secret", "token"}
BEARER_PATTERN = re.compile(r"(?i)\bbearer\s+([A-Za-z0-9._~+/=-]{16,})")
AUTHORIZATION_BASIC_PATTERN = re.compile(
    r"(?i)\bauthorization\s*:\s*basic\s+([A-Za-z0-9+/]{12,}={0,2})"
)
GITHUB_TOKEN_PATTERN = re.compile(
    r"\b(?:(?:gho|ghp|ghs|ghu|ghr)_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b"
)
ASSIGNED_CREDENTIAL_PATTERN = re.compile(
    r"(?i)\b(?:api[_-]?token|github[_-]?token|cloudflare[_-]?(?:api[_-]?)?token|password|secret)\b"
    r"[\"']?\s*[:=]\s*[\"']?([A-Za-z0-9._~+/=-]{8,})"
)
PLACEHOLDER_MARKERS = (
    "changeme",
    "example",
    "placeholder",
    "redacted",
    "replace_me",
    "your-",
    "your_",
)


class ReleaseVerificationError(ValueError):
    pass


def _reject_forbidden_member(name: str) -> None:
    path = PurePosixPath(name)
    lowered_parts = tuple(part.lower() for part in path.parts)
    basename = lowered_parts[-1]
    if "gcm_deck" in lowered_parts:
        raise ReleaseVerificationError(f"release contains historical package path: {name}")
    if basename == "gcm_config.example.json":
        raise ReleaseVerificationError(f"release contains historical config: {name}")
    if basename == "game_cheats_deck_config.json":
        raise ReleaseVerificationError(f"release contains real config: {name}")
    if any(marker in basename for marker in SECRET_MARKERS):
        raise ReleaseVerificationError(f"release contains secret-like file: {name}")
    if basename.endswith(".map"):
        raise ReleaseVerificationError(f"release contains source map: {name}")
    if any(part in CACHE_PARTS for part in lowered_parts) or basename.endswith((".pyc", ".pyo")):
        raise ReleaseVerificationError(f"release contains cache content: {name}")
    if path.suffix.lower() in TRAINER_SUFFIXES:
        raise ReleaseVerificationError(f"release contains trainer payload: {name}")
    if any(part in VCS_OR_DEPLOYMENT_PARTS for part in lowered_parts):
        raise ReleaseVerificationError(f"release contains nested VCS or deployment content: {name}")


def _is_placeholder(value: str) -> bool:
    normalized = value.strip().lower()
    return not normalized or normalized.startswith(("${", "<", "[")) or any(
        marker in normalized for marker in PLACEHOLDER_MARKERS
    )


def _contains_embedded_credential(text: str) -> bool:
    if GITHUB_TOKEN_PATTERN.search(text):
        return True
    values = [match.group(1) for match in BEARER_PATTERN.finditer(text)]
    values.extend(match.group(1) for match in AUTHORIZATION_BASIC_PATTERN.finditer(text))
    values.extend(match.group(1) for match in ASSIGNED_CREDENTIAL_PATTERN.finditer(text))
    return any(not _is_placeholder(value) for value in values)


def _verify_member_type(info: zipfile.ZipInfo) -> None:
    unix_mode = info.external_attr >> 16
    if info.create_system != 3:
        raise ReleaseVerificationError(f"release contains non-regular file metadata: {info.filename}")
    if info.is_dir():
        if not stat.S_ISDIR(unix_mode):
            raise ReleaseVerificationError(f"release contains non-regular file metadata: {info.filename}")
        return
    if not stat.S_ISREG(unix_mode):
        raise ReleaseVerificationError(f"release contains non-regular file: {info.filename}")


def verify_release(zip_path: Path | str, checksum_path: Path | str) -> dict[str, str]:
    archive_path = Path(zip_path)
    sums_path = Path(checksum_path)
    if not archive_path.is_file():
        raise ReleaseVerificationError(f"release ZIP does not exist: {archive_path}")

    try:
        with zipfile.ZipFile(archive_path) as archive:
            infos = archive.infolist()
            for info in infos:
                _verify_member_type(info)
            all_names = [info.filename for info in infos]
            members = [info.filename for info in infos if not info.is_dir()]
            if not members or any(
                PurePosixPath(name).is_absolute()
                or ".." in PurePosixPath(name).parts
                or not name.startswith(f"{EXPECTED_ROOT}/")
                for name in all_names
            ):
                raise ReleaseVerificationError(
                    f"release ZIP must have exactly one {EXPECTED_ROOT}/ root"
                )
            if len(all_names) != len(set(all_names)):
                raise ReleaseVerificationError("release ZIP contains duplicate member names")

            for info in infos:
                if info.is_dir():
                    continue
                _reject_forbidden_member(info.filename)
                try:
                    text = archive.read(info).decode("utf-8")
                except UnicodeDecodeError:
                    continue
                if _contains_embedded_credential(text):
                    raise ReleaseVerificationError(
                        f"release contains embedded credential: {info.filename}"
                    )

            names = set(members)
            missing_release = sorted(REQUIRED_RELEASE_FILES - names)
            if missing_release:
                raise ReleaseVerificationError(f"missing required release file: {missing_release[0]}")
            missing_runtime = sorted(REQUIRED_RUNTIME_FILES - names)
            if missing_runtime:
                raise ReleaseVerificationError(f"missing required runtime file: {missing_runtime[0]}")

            package = json.loads(archive.read(f"{EXPECTED_ROOT}/package.json"))
    except (OSError, zipfile.BadZipFile, json.JSONDecodeError) as error:
        raise ReleaseVerificationError(f"invalid release ZIP: {error}") from error

    version = package.get("version")
    if version != EXPECTED_VERSION:
        raise ReleaseVerificationError(
            f"package version must be {EXPECTED_VERSION}; found {version!r}"
        )
    expected_name = f"{EXPECTED_ROOT}-v{EXPECTED_VERSION}.zip"
    if archive_path.name != expected_name:
        raise ReleaseVerificationError(f"release ZIP name must be {expected_name}")

    digest = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    sums_path.parent.mkdir(parents=True, exist_ok=True)
    sums_path.write_text(f"{digest}  {archive_path.name}\n", encoding="utf-8", newline="\n")
    return {"name": archive_path.name, "version": version, "sha256": digest}


def main() -> None:
    parser = argparse.ArgumentParser(description="Verify the public Game Cheats Deck release ZIP.")
    parser.add_argument("zip_path", type=Path)
    parser.add_argument(
        "--checksums",
        type=Path,
        default=Path("release/SHA256SUMS.txt"),
        help="checksum output path (default: release/SHA256SUMS.txt)",
    )
    args = parser.parse_args()
    result = verify_release(args.zip_path, args.checksums)
    print(f"{result['sha256']}  {result['name']}")


if __name__ == "__main__":
    main()
