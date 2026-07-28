from __future__ import annotations

import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_readme_screenshot_reference_exists_locally():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    canonical_path = "docs/screenshots/gc-deck-steamos.jpg"
    match = re.search(r"docs/screenshots/([^\s)]+)", readme)

    assert match is not None
    assert canonical_path in readme
    obsolete_screenshot = "".join(("docs/screenshots/g", "cm-deck-steam-deck.jpg"))
    assert obsolete_screenshot not in readme
    assert match.group(1) == "gc-deck-steamos.jpg"
    assert (ROOT / canonical_path).is_file()


def test_secret_scan_does_not_upload_or_summarize_findings():
    workflow = (ROOT / ".github/workflows/secret-scan.yml").read_text(encoding="utf-8")

    assert "GITLEAKS_ENABLE_UPLOAD_ARTIFACT: false" in workflow
    assert "GITLEAKS_ENABLE_SUMMARY: false" in workflow
    assert "actions/upload-artifact" not in workflow


def test_ci_uploads_only_public_zip_and_checksum():
    workflow = (ROOT / ".github/workflows/ci.yml").read_text(encoding="utf-8")

    assert workflow.count("actions/upload-artifact") == 1
    artifact_block = workflow.split("actions/upload-artifact", 1)[1]
    assert "release/game-cheats-deck-v0.1.3.zip" in artifact_block
    assert "release/SHA256SUMS.txt" in artifact_block
    assert ".sarif" not in artifact_block


def test_readme_documents_log_path_and_offline_index_behavior_in_both_languages():
    readme = (ROOT / "README.md").read_text(encoding="utf-8")

    assert readme.count("/home/deck/homebrew/logs/game-cheats-deck/") == 2
    assert readme.count("journalctl -u plugin_loader") == 2
    assert "An existing local index remains searchable offline" in readme
    assert "First-time index setup, refresh, and trainer downloads require network access" in readme
    assert "已有本地索引时仍可离线搜索" in readme
    assert "首次建立索引、刷新索引和下载训练器需要网络" in readme
    assert "/home/deck/homebrew/logs/game-cheats-deck/log.txt" not in readme
    assert "/home/deck/homebrew/logs/game-cheats-deck/plugin.log" not in readme


def test_title_translation_docs_are_public_and_locally_reproducible():
    paths = [
        ROOT / "docs/superpowers/plans/2026-07-01-title-translations.md",
        ROOT / "docs/superpowers/specs/2026-07-01-title-translations-design.md",
    ]
    combined = "\n".join(path.read_text(encoding="utf-8") for path in paths)
    lowered = combined.lower()

    for forbidden in (
        "agentic workers",
        "private mirror",
        ".deployment",
        "namespace id",
        "namespace-id",
        "deploy worker",
        "put translation json into kv",
    ):
        assert forbidden not in lowered
    assert "python tools/build_title_translations.py" in combined
    assert "python -m pytest -q backend/tests/test_title_translations_builder.py" in combined
