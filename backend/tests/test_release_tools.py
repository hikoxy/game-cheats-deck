from __future__ import annotations

import hashlib
import json
import os
import stat
import zipfile
from pathlib import Path

import pytest

from tools.package_decky import package_decky
from tools.verify_release import ReleaseVerificationError, verify_release


VERSION = "0.1.3"
PACKAGE_ROOT = "game-cheats-deck"
PYTHON_PACKAGE = "game_cheats_deck"


def _write_project(root: Path) -> None:
    files = {
        "package.json": json.dumps({"name": PACKAGE_ROOT, "version": VERSION}),
        "plugin.json": json.dumps({"name": "Game Cheats Deck", "author": "hikoxy"}),
        "README.md": "# Game Cheats Deck\n",
        "LICENSE": "GPL license text\n",
        "NOTICE": "Third-party notices\n",
        "backend/main.py": "class Plugin:\n    pass\n",
        f"backend/{PYTHON_PACKAGE}/__init__.py": "",
        f"backend/{PYTHON_PACKAGE}/backend.py": "",
        f"backend/{PYTHON_PACKAGE}/binding_registry.py": "",
        f"backend/{PYTHON_PACKAGE}/launch_options.py": "",
        f"backend/{PYTHON_PACKAGE}/mirror.py": "",
        "data/title-translations.json": '{"entries": []}\n',
        "dist/index.js": "export default {};\n",
        "game_cheats_deck_config.example.json": '{"base_url": "https://example.invalid"}\n',
    }
    for relative, content in files.items():
        path = root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def _valid_zip(tmp_path: Path) -> Path:
    project = tmp_path / "project"
    _write_project(project)
    return package_decky(project)


def _regular_info(name: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = (stat.S_IFREG | 0o644) << 16
    return info


def _rewrite_zip(
    zip_path: Path,
    *,
    add: tuple[str | zipfile.ZipInfo, bytes] | None = None,
    remove: str | None = None,
) -> None:
    with zipfile.ZipFile(zip_path) as archive:
        entries = [(info, archive.read(info)) for info in archive.infolist() if info.filename != remove]
    if add is not None:
        name_or_info, payload = add
        entries.append((name_or_info if isinstance(name_or_info, zipfile.ZipInfo) else _regular_info(name_or_info), payload))
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for info, payload in entries:
            archive.writestr(info, payload)


def test_package_is_deterministic_and_has_fixed_portable_metadata(tmp_path):
    project = tmp_path / "project"
    _write_project(project)

    first = package_decky(project)
    first_bytes = first.read_bytes()
    for path in project.rglob("*"):
        if path.is_file():
            os.utime(path, (2_000_000_000, 2_000_000_000))
    second = package_decky(project)

    assert hashlib.sha256(second.read_bytes()).digest() == hashlib.sha256(first_bytes).digest()
    with zipfile.ZipFile(second) as archive:
        assert archive.namelist() == sorted(archive.namelist())
        assert {info.date_time for info in archive.infolist()} == {(2020, 1, 1, 0, 0, 0)}
        assert {info.external_attr >> 16 for info in archive.infolist()} == {0o100644}
        assert all(name.startswith(f"{PACKAGE_ROOT}/") for name in archive.namelist())


def test_package_is_identical_for_lf_and_crlf_worktrees(tmp_path):
    lf_project = tmp_path / "lf-project"
    crlf_project = tmp_path / "crlf-project"
    _write_project(lf_project)
    _write_project(crlf_project)
    for lf_path in lf_project.rglob("*"):
        if not lf_path.is_file():
            continue
        normalized = lf_path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        lf_path.write_bytes(normalized)
        relative = lf_path.relative_to(lf_project)
        (crlf_project / relative).write_bytes(normalized.replace(b"\n", b"\r\n"))

    lf_zip = package_decky(lf_project)
    crlf_zip = package_decky(crlf_project)

    assert crlf_zip.read_bytes() == lf_zip.read_bytes()


def test_verify_release_accepts_public_zip_and_replaces_checksum_file(tmp_path):
    zip_path = _valid_zip(tmp_path)
    checksum_file = tmp_path / "release" / "SHA256SUMS.txt"
    checksum_file.parent.mkdir()
    checksum_file.write_text("stale entry\n", encoding="utf-8")

    result = verify_release(zip_path, checksum_file)

    digest = hashlib.sha256(zip_path.read_bytes()).hexdigest()
    assert result == {"name": zip_path.name, "version": VERSION, "sha256": digest}
    assert checksum_file.read_text(encoding="utf-8") == f"{digest}  {zip_path.name}\n"


@pytest.mark.parametrize(
    ("member", "payload", "message"),
    [
        ("other-root/file.txt", b"bad root", f"exactly one {PACKAGE_ROOT}/ root"),
        (f"{PACKAGE_ROOT}/game_cheats_deck_config.json", b"{}", "real config"),
        (f"{PACKAGE_ROOT}/api-token.txt", b"secret", "secret-like"),
        (f"{PACKAGE_ROOT}/dist/index.js.map", b"{}", "source map"),
        (f"{PACKAGE_ROOT}/{PYTHON_PACKAGE}/__pycache__/x.pyc", b"cache", "cache"),
        (f"{PACKAGE_ROOT}/trainers/game.exe", b"MZ", "trainer payload"),
        (f"{PACKAGE_ROOT}/.git/config", b"repo", "VCS or deployment"),
        (f"{PACKAGE_ROOT}/.deployment/notes.md", b"private", "VCS or deployment"),
        (f"{PACKAGE_ROOT}/gcm_deck/backend.py", b"", "historical package path"),
        (f"{PACKAGE_ROOT}/gcm_config.example.json", b"{}", "historical config"),
    ],
)
def test_verify_release_rejects_non_public_content(tmp_path, member, payload, message):
    zip_path = _valid_zip(tmp_path)
    _rewrite_zip(zip_path, add=(member, payload))

    with pytest.raises(ReleaseVerificationError, match=message):
        verify_release(zip_path, tmp_path / "SHA256SUMS.txt")


@pytest.mark.parametrize(
    ("missing", "message"),
    [
        (f"{PACKAGE_ROOT}/dist/index.js", "missing required runtime file"),
        (f"{PACKAGE_ROOT}/README.md", "missing required release file"),
        (f"{PACKAGE_ROOT}/LICENSE", "missing required release file"),
        (f"{PACKAGE_ROOT}/NOTICE", "missing required release file"),
        (f"{PACKAGE_ROOT}/package.json", "missing required release file"),
        (f"{PACKAGE_ROOT}/plugin.json", "missing required release file"),
        (f"{PACKAGE_ROOT}/{PYTHON_PACKAGE}/binding_registry.py", "missing required runtime file"),
        (f"{PACKAGE_ROOT}/{PYTHON_PACKAGE}/launch_options.py", "missing required runtime file"),
        (f"{PACKAGE_ROOT}/{PYTHON_PACKAGE}/mirror.py", "missing required runtime file"),
        (f"{PACKAGE_ROOT}/{PYTHON_PACKAGE}/title-translations.json", "missing required runtime file"),
        (f"{PACKAGE_ROOT}/game_cheats_deck_config.example.json", "missing required runtime file"),
    ],
)
def test_verify_release_rejects_missing_required_files(tmp_path, missing, message):
    zip_path = _valid_zip(tmp_path)
    _rewrite_zip(zip_path, remove=missing)

    with pytest.raises(ReleaseVerificationError, match=message):
        verify_release(zip_path, tmp_path / "SHA256SUMS.txt")


def test_verify_release_rejects_wrong_package_version(tmp_path):
    zip_path = _valid_zip(tmp_path)
    _rewrite_zip(
        zip_path,
        remove=f"{PACKAGE_ROOT}/package.json",
        add=(f"{PACKAGE_ROOT}/package.json", b'{"name":"game-cheats-deck","version":"9.9.9"}'),
    )

    with pytest.raises(ReleaseVerificationError, match="package version must be 0.1.3"):
        verify_release(zip_path, tmp_path / "SHA256SUMS.txt")


@pytest.mark.parametrize("file_type", [stat.S_IFLNK, stat.S_IFIFO])
def test_verify_release_rejects_symlinks_and_special_files(tmp_path, file_type):
    zip_path = _valid_zip(tmp_path)
    unsafe = zipfile.ZipInfo(f"{PACKAGE_ROOT}/{PYTHON_PACKAGE}/unsafe.py", (2020, 1, 1, 0, 0, 0))
    unsafe.create_system = 3
    unsafe.external_attr = (file_type | 0o777) << 16
    _rewrite_zip(zip_path, add=(unsafe, b"../../outside"))

    with pytest.raises(ReleaseVerificationError, match="non-regular file"):
        verify_release(zip_path, tmp_path / "SHA256SUMS.txt")


@pytest.mark.parametrize(
    "payload",
    [
        b'Authorization: Bearer ghp_1234567890abcdefghijklmnopqrstuv',
        b'{"api_token":"real-production-token-123456"}',
        b'password = "correct-horse-battery-staple"',
        b'ghp_1234567890abcdefghijklmnopqrstuvwxyz',
        b'ghs_1234567890abcdefghijklmnopqrstuvwxyz',
        b'ghu_1234567890abcdefghijklmnopqrstuvwxyz',
        b'ghr_1234567890abcdefghijklmnopqrstuvwxyz',
        b'GITHUB_TOKEN=gho_1234567890abcdefghijklmnopqrstuvwxyz',
        b'github_pat_11AA0_ABCDEFGHIJKLMNOPQRSTUVWXYZ_1234567890',
        b'cloudflare_api_token = "0123456789abcdef0123456789abcdef01234567"',
        b'Authorization: Basic dXNlcjpjb3JyZWN0LWhvcnNl',
    ],
)
def test_verify_release_rejects_embedded_high_confidence_credentials(tmp_path, payload):
    zip_path = _valid_zip(tmp_path)
    _rewrite_zip(
        zip_path,
        remove=f"{PACKAGE_ROOT}/README.md",
        add=(f"{PACKAGE_ROOT}/README.md", payload),
    )

    with pytest.raises(ReleaseVerificationError, match="embedded credential"):
        verify_release(zip_path, tmp_path / "SHA256SUMS.txt")


@pytest.mark.parametrize(
    "payload",
    [
        b'Authorization: Bearer <token>',
        b'Authorization: Basic <credentials>',
        b'{"api_token":"YOUR_TOKEN_HERE"}',
        b'This document discusses password and secret handling without values.',
        b'Base64 discussion example: QWxhZGRpbjpvcGVuIHNlc2FtZQ==',
    ],
)
def test_verify_release_allows_placeholders_and_security_discussion(tmp_path, payload):
    zip_path = _valid_zip(tmp_path)
    _rewrite_zip(
        zip_path,
        remove=f"{PACKAGE_ROOT}/README.md",
        add=(f"{PACKAGE_ROOT}/README.md", payload),
    )

    verify_release(zip_path, tmp_path / "SHA256SUMS.txt")


def _directory_info(name: str) -> zipfile.ZipInfo:
    info = zipfile.ZipInfo(name, (2020, 1, 1, 0, 0, 0))
    info.create_system = 3
    info.external_attr = (stat.S_IFDIR | 0o755) << 16
    return info


def test_verify_release_accepts_unix_directory_entries_inside_public_root(tmp_path):
    zip_path = _valid_zip(tmp_path)
    _rewrite_zip(zip_path, add=(_directory_info(f"{PACKAGE_ROOT}/empty/"), b""))

    verify_release(zip_path, tmp_path / "SHA256SUMS.txt")


def test_verify_release_rejects_foreign_empty_root_directory(tmp_path):
    zip_path = _valid_zip(tmp_path)
    _rewrite_zip(zip_path, add=(_directory_info("other-root/"), b""))

    with pytest.raises(ReleaseVerificationError, match=f"exactly one {PACKAGE_ROOT}/ root"):
        verify_release(zip_path, tmp_path / "SHA256SUMS.txt")
