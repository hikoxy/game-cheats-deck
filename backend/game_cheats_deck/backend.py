from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unicodedata
import urllib.request
import uuid
from difflib import SequenceMatcher
from urllib.parse import urlparse
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any, Protocol

from game_cheats_deck.binding_registry import BindingRegistry
from game_cheats_deck.launch_options import bind_trainer_launch_options, unbind_trainer_launch_options
from game_cheats_deck.mirror import USER_AGENT, _open_validated_redirects, _urlopen_kwargs


class Mirror(Protocol):
    def fling_index(self) -> dict[str, Any]: ...

    def fling_download_url(self, entry: dict[str, Any]) -> dict[str, Any]: ...


TRAINER_EXTENSIONS = {".exe", ".ct", ".cetrainer"}
FLING_DOWNLOAD_HOSTS = {"flingtrainer.com", "www.flingtrainer.com", "archive.flingtrainer.com"}
MAX_DOWNLOAD_BYTES = 512 * 1024 * 1024
MAX_ARCHIVE_MEMBERS = 4096
MAX_ARCHIVE_UNCOMPRESSED_BYTES = 2 * 1024 * 1024 * 1024
COPY_CHUNK_BYTES = 1024 * 1024
FUZZY_CANDIDATE_LIMIT = 5
FUZZY_CANDIDATE_MIN_SCORE = 0.72
MIN_SUBSTRING_QUERY_LENGTH = 3
ROMAN_NUMERAL_WORDS = {
    "ii": "2",
    "iii": "3",
    "iv": "4",
    "vi": "6",
    "vii": "7",
    "viii": "8",
    "ix": "9",
}
ROMAN_NUMERAL_PATTERN = re.compile(
    r"(^|[^a-z0-9])(viii|vii|vi|ix|iv|iii|ii)(?=$|[^a-z0-9])",
    re.IGNORECASE,
)
CHINESE_NUMERAL_TRANSLATION = str.maketrans(
    {
        "\u3007": "0",
        "\u96f6": "0",
        "\u4e00": "1",
        "\u58f9": "1",
        "\u4e8c": "2",
        "\u4e24": "2",
        "\u8d30": "2",
        "\u4e09": "3",
        "\u53c1": "3",
        "\u53c3": "3",
        "\u56db": "4",
        "\u8086": "4",
        "\u4e94": "5",
        "\u4f0d": "5",
        "\u516d": "6",
        "\u9646": "6",
        "\u4e03": "7",
        "\u67d2": "7",
        "\u516b": "8",
        "\u634c": "8",
        "\u4e5d": "9",
        "\u7396": "9",
        "\u5341": "10",
        "\u62fe": "10",
    }
)
TITLE_EQUIVALENT_REPLACEMENTS = (
    ("人中之龍", "如龙"),
    ("人中之龙", "如龙"),
    ("龍が如く", "如龙"),
    ("龙が如く", "如龙"),
    ("極", "极"),
)
CHINESE_LOCALES = {"zh-CN", "zh_CN", "zh-TW", "zh_TW"}
CHINESE_TRAINER_ORIGIN_PREFIXES = {
    "fling_main": "风灵",
    "fling_archive": "风灵",
    "xiaoxing": "小幸",
    "the_cheat_script": "CT",
    "ct_other": "CT",
    "gcm": "GCM",
    "other": "其他",
}


def _safe_name(value: str) -> str:
    return "".join("_" if char in '<>:"/\\|?*' else char for char in value).strip() or "trainer"


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
      for chunk in iter(lambda: file.read(1024 * 1024), b""):
          digest.update(chunk)
    return digest.hexdigest()


def _external_tool_environment() -> dict[str, str]:
    return {key: value for key, value in os.environ.items() if not key.startswith("LD_")}


def _matches_entry(entry: dict[str, Any], query: str, translations: list[dict[str, Any]] | None = None) -> bool:
    lowered = query.lower()
    terms = [str(value) for value in entry.values() if value]
    terms.extend(_translation_terms_for_entry(entry, translations or []))
    joined = " ".join(term.lower() for term in terms)
    if lowered in joined:
        return True
    compact_query = _compact_search_text(query)
    return bool(compact_query) and any(compact_query in _compact_search_text(term) for term in terms)


def _compact_search_text(value: str) -> str:
    without_symbols = "".join(
        char for char in value if not unicodedata.category(char).startswith("S")
    )
    normalized = unicodedata.normalize("NFKC", without_symbols).lower().replace("&", "and")
    for source, replacement in TITLE_EQUIVALENT_REPLACEMENTS:
        normalized = normalized.replace(source, replacement)
    normalized = normalized.translate(CHINESE_NUMERAL_TRANSLATION)
    normalized = ROMAN_NUMERAL_PATTERN.sub(
        lambda match: f"{match.group(1)}{ROMAN_NUMERAL_WORDS[match.group(2).lower()]}",
        normalized,
    )
    return "".join(char for char in normalized if char.isalnum())


def _search_words(value: str) -> tuple[str, ...]:
    normalized = unicodedata.normalize("NFKC", value).lower()
    normalized = normalized.replace("\u2019s", "").replace("'s", "")
    normalized = ROMAN_NUMERAL_PATTERN.sub(
        lambda match: f"{match.group(1)}{ROMAN_NUMERAL_WORDS[match.group(2).lower()]}",
        normalized,
    )
    return tuple(re.findall(r"[a-z0-9]+", normalized))


def _numbers_conflict(query_numbers: tuple[str, ...], term_numbers: tuple[str, ...]) -> bool:
    return bool(query_numbers and term_numbers and query_numbers != term_numbers)


def _compile_search_term(value: str) -> dict[str, Any]:
    compact = _compact_search_text(value)
    words = _search_words(value)
    return {
        "compact": compact,
        "numbers": tuple(re.findall(r"\d+", compact)),
        "words": frozenset(words),
        "acronym": "".join(word[0] for word in words),
    }


def _translation_terms_for_entry(entry: dict[str, Any], translations: list[dict[str, Any]]) -> list[str]:
    return _translation_terms_from_lookup(entry, _translation_terms_lookup(translations))


def _translation_terms_lookup(translations: list[dict[str, Any]]) -> dict[str, list[str]]:
    lookup: dict[str, list[str]] = {}
    for translation in translations:
        translated_game = _compact_search_text(str(translation.get("en") or ""))
        if not translated_game:
            continue
        terms = lookup.setdefault(translated_game, [])
        for key in ("zh", "aliases", "pinyin"):
            value = translation.get(key)
            if isinstance(value, str) and value:
                terms.append(value)
            elif isinstance(value, list):
                terms.extend(str(item) for item in value if item)
    return {game: list(dict.fromkeys(terms)) for game, terms in lookup.items()}


def _translation_terms_from_lookup(entry: dict[str, Any], lookup: dict[str, list[str]]) -> list[str]:
    entry_game = _compact_search_text(str(entry.get("game_name") or ""))
    trainer_name = str(entry.get("trainer_name") or "")
    trainer_game_name = trainer_name[:-8] if trainer_name.lower().endswith(" trainer") else trainer_name
    trainer_game = _compact_search_text(trainer_game_name)
    terms = [*lookup.get(entry_game, []), *lookup.get(trainer_game, [])]
    return list(dict.fromkeys(terms))


def _primary_title_translation(entry: dict[str, Any], translations: list[dict[str, Any]]) -> str | None:
    entry_game = _compact_search_text(str(entry.get("game_name") or ""))
    trainer_name = str(entry.get("trainer_name") or "")
    trainer_game_name = trainer_name[:-8] if trainer_name.lower().endswith(" trainer") else trainer_name
    trainer_game = _compact_search_text(trainer_game_name)
    for translation in translations:
        translated_game = _compact_search_text(str(translation.get("en") or ""))
        if translated_game not in {entry_game, trainer_game}:
            continue
        localized_name = str(translation.get("zh") or "").strip()
        if localized_name:
            return localized_name
    return None


def _localized_trainer_name(
    entry: dict[str, Any],
    locale: str,
    translations: list[dict[str, Any]],
) -> str:
    original_name = str(
        entry.get("original_trainer_name")
        or entry.get("trainer_name")
        or entry.get("game_name")
        or "trainer"
    )
    if locale not in CHINESE_LOCALES:
        return original_name

    author = str(entry.get("author") or "").strip()
    origin = str(entry.get("origin") or "other").lower()
    source = author or CHINESE_TRAINER_ORIGIN_PREFIXES.get(
        origin,
        CHINESE_TRAINER_ORIGIN_PREFIXES["other"],
    )
    prefix = f"[{source}]" if source else ""
    game_name = str(entry.get("game_name") or "").strip()
    if game_name.lower() == "none":
        display_name = str(entry.get("custom_name_zh") or entry.get("custom_name") or "").strip()
        return f"{prefix} {display_name}".strip()

    localized_game_name = _primary_title_translation(entry, translations) or game_name
    suffix = str(entry.get("custom_name_zh") or entry.get("custom_name") or "修改器").strip()
    return f"{prefix}《{localized_game_name}》{suffix}"


def _localized_entry(
    entry: dict[str, Any],
    locale: str,
    translations: list[dict[str, Any]],
) -> dict[str, Any]:
    original_name = str(
        entry.get("original_trainer_name")
        or entry.get("trainer_name")
        or entry.get("game_name")
        or "trainer"
    )
    localized_name = _localized_trainer_name(entry, locale, translations)
    if localized_name == original_name:
        return entry
    localized = dict(entry)
    localized["trainer_name"] = localized_name
    localized["original_trainer_name"] = original_name
    localized["display_locale"] = "zh-CN"
    return localized


def _game_aliases_for_entry(entry: dict[str, Any], translations: list[dict[str, Any]]) -> list[str]:
    aliases = [str(entry.get("game_name") or ""), *_translation_terms_for_entry(entry, translations)]
    return list(dict.fromkeys(alias for alias in aliases if alias))


def _fuzzy_terms_for_entry(entry: dict[str, Any], translations: list[dict[str, Any]]) -> list[str]:
    terms = [
        str(entry.get("game_name") or ""),
        str(entry.get("trainer_name") or ""),
        *_translation_terms_for_entry(entry, translations),
    ]
    return list(dict.fromkeys(term for term in terms if term))


def _compiled_entry_match_tier(record: dict[str, Any], query: str) -> int | None:
    compact_query = _compact_search_text(query)
    if len(compact_query) < 2:
        return None

    query_numbers = tuple(re.findall(r"\d+", compact_query))
    query_is_short_latin = compact_query.isascii() and len(compact_query) < MIN_SUBSTRING_QUERY_LENGTH
    query_acronym = compact_query if compact_query.isascii() else ""
    best_tier: int | None = None

    for term in record["match_terms"]:
        compact_term = term["compact"]
        if not compact_term or _numbers_conflict(query_numbers, term["numbers"]):
            continue

        tier: int | None = None
        if compact_query == compact_term:
            tier = 0
        elif not query_is_short_latin and compact_query in compact_term:
            tier = 1
        elif (
            len(query_acronym) >= 2
            and len(term["acronym"]) >= 2
            and (
                query_acronym == term["acronym"]
                or (len(query_acronym) >= 3 and term["acronym"].startswith(query_acronym))
            )
        ):
            tier = 2
        elif query_is_short_latin and compact_query in term["words"]:
            tier = 3

        if tier is not None and (best_tier is None or tier < best_tier):
            best_tier = tier
            if tier == 0:
                break
    return best_tier


def _fuzzy_score(query: str, term: str) -> float:
    compact_query = _compact_search_text(query)
    compact_term = _compact_search_text(term)
    if len(compact_query) < 3 or len(compact_term) < 3:
        return 0.0

    query_numbers = tuple(re.findall(r"\d+", compact_query))
    term_numbers = tuple(re.findall(r"\d+", compact_term))
    if _numbers_conflict(query_numbers, term_numbers):
        return 0.0
    if query_numbers and not term_numbers:
        return 0.0

    score = SequenceMatcher(None, compact_query, compact_term).ratio()
    return score


def _is_windows_executable(path: Path) -> bool:
    try:
        with path.open("rb") as file:
            return file.read(2) == b"MZ"
    except OSError:
        return False


def _decode_process_output(value: bytes | str | None) -> str:
    if value is None:
        return ""
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace").strip()
    return value.strip()


def _official_fling_url(value: str) -> bool:
    try:
        parsed = urlparse(value)
        return (
            parsed.scheme == "https"
            and parsed.hostname is not None
            and parsed.hostname.lower() in FLING_DOWNLOAD_HOSTS
            and parsed.username is None
            and parsed.password is None
            and parsed.port in (None, 443)
        )
    except ValueError:
        return False


def _require_official_fling_url(value: str) -> None:
    if not _official_fling_url(value):
        raise ValueError("download URL must be an official HTTPS FLiNG URL")


def _validated_member_destination(root: Path, member_name: str) -> Path:
    normalized = member_name.replace("\\", "/")
    if (
        not normalized
        or "\x00" in normalized
        or normalized.startswith("/")
        or re.match(r"^[a-zA-Z]:", normalized)
    ):
        raise ValueError(f"unsafe archive member path: {member_name}")
    relative = PurePosixPath(normalized)
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"unsafe archive member path: {member_name}")
    destination = root.joinpath(*relative.parts).resolve()
    resolved_root = root.resolve()
    try:
        destination.relative_to(resolved_root)
    except ValueError:
        raise ValueError(f"unsafe archive member path: {member_name}") from None
    return destination


class GameCheatsDeckBackend:
    def __init__(
        self,
        data_dir: str | Path,
        mirror: Mirror,
        title_translations_path: str | Path | None = None,
    ):
        self.data_dir = Path(data_dir)
        self.mirror = mirror
        self.download_dir = self.data_dir / "trainers"
        self.binding_registry = BindingRegistry(self.data_dir)
        self.fling_index_path = self.data_dir / "fling_index.json"
        self.title_translations_path = (
            Path(title_translations_path)
            if title_translations_path is not None
            else Path(__file__).with_name("title-translations.json")
        )
        self._compiled_search_signature: tuple[int, int, int, int] | None = None
        self._compiled_search_records: list[dict[str, Any]] = []
        self.download_dir.mkdir(parents=True, exist_ok=True)

    def list_bindings(self) -> list[dict[str, Any]]:
        return self.binding_registry.list()

    def is_trainer_safely_tracked(self, trainer_id: str) -> bool:
        return self.binding_registry.is_trainer_safely_tracked(trainer_id)

    def record_binding(self, appid: int, trainer_id: str, trainer_path: str) -> None:
        self.binding_registry.record(appid, trainer_id, trainer_path, self._now())

    def forget_binding(self, appid: int) -> None:
        self.binding_registry.forget(appid)

    def bind_launch_options(self, appid: int, current_options: str, trainer_path: str) -> str:
        record = next((item for item in self.binding_registry.list() if item["appid"] == appid), None)
        return bind_trainer_launch_options(
            current_options,
            trainer_path,
            record["trainer_path"] if record else None,
        )

    def unbind_launch_options(self, appid: int, current_options: str) -> str:
        record = next((item for item in self.binding_registry.list() if item["appid"] == appid), None)
        if record is None:
            from game_cheats_deck.launch_options import LaunchOptionsConflictError
            raise LaunchOptionsConflictError("no GC Deck binding record exists for this app")
        return unbind_trainer_launch_options(current_options, record["trainer_path"])

    def search(self, query: str, locale: str = "en") -> list[dict[str, Any]]:
        normalized = query.strip()
        if len(normalized) < 2:
            return []
        local_records = self._compiled_local_search_records()
        if not local_records:
            self.refresh_fling_index()
            local_records = self._compiled_local_search_records()
        tiered_records = [
            (tier, record)
            for record in local_records
            if (tier := _compiled_entry_match_tier(record, normalized)) is not None
        ]
        if not tiered_records:
            return []
        best_tier = min(tier for tier, _record in tiered_records)
        results = [record["entry"] for tier, record in tiered_records if tier == best_tier]
        deduped: list[dict[str, Any]] = []
        seen: set[str] = set()
        for entry in results:
            entry_id = str(entry.get("id", ""))
            if entry_id in seen:
                continue
            seen.add(entry_id)
            deduped.append(entry)
        if locale not in CHINESE_LOCALES:
            return deduped
        translations = self._read_title_translations()
        return [_localized_entry(entry, locale, translations) for entry in deduped]

    def fuzzy_candidates(self, query: str, locale: str = "en") -> list[dict[str, Any]]:
        normalized = query.strip()
        if len(normalized) < 2:
            return []

        local_records = self._compiled_local_search_records()
        if not local_records:
            return []

        candidates: dict[str, tuple[float, dict[str, Any]]] = {}
        for record in local_records:
            entry = record["entry"]
            best_score = max(
                (_fuzzy_score(normalized, term) for term in record["fuzzy_terms"]),
                default=0.0,
            )
            if best_score < FUZZY_CANDIDATE_MIN_SCORE:
                continue
            entry_id = str(entry.get("id") or "")
            if not entry_id:
                continue
            previous = candidates.get(entry_id)
            if previous is None or best_score > previous[0]:
                candidate = dict(entry)
                candidate["match_score"] = round(best_score, 3)
                candidates[entry_id] = (best_score, candidate)

        ordered = sorted(
            candidates.values(),
            key=lambda item: (-item[0], str(item[1].get("trainer_name") or "").lower()),
        )
        results = [entry for _, entry in ordered[:FUZZY_CANDIDATE_LIMIT]]
        if locale not in CHINESE_LOCALES:
            return results
        translations = self._read_title_translations()
        return [_localized_entry(entry, locale, translations) for entry in results]

    def search_with_candidates(
        self,
        query: str,
        locale: str = "en",
    ) -> dict[str, list[dict[str, Any]]]:
        results = self.search(query, locale)
        return {
            "results": results,
            "candidates": [] if results else self.fuzzy_candidates(query, locale),
        }

    def ensure_fling_index(self) -> dict[str, Any]:
        local = self._read_local_fling_index()
        entries = local.get("entries", []) if isinstance(local.get("entries"), list) else []
        if entries:
            return {
                "ok": True,
                "cached": True,
                "entries": len(entries),
                "fetched_at": local.get("fetched_at"),
            }
        return self.refresh_fling_index()

    def refresh_fling_index(self) -> dict[str, Any]:
        try:
            index = self.mirror.fling_index()
            entries = index.get("entries", [])
            if not isinstance(entries, list):
                raise ValueError("FLiNG index response did not include entries")
            fetched_at = str(index.get("fetched_at") or self._now())
            payload = {"fetched_at": fetched_at, "entries": entries}
            self.fling_index_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            self._compiled_search_signature = None
            self._compiled_search_records = []
            return {
                "ok": True,
                "cached": False,
                "entries": len(entries),
                "fetched_at": fetched_at,
            }
        except Exception as exc:
            local = self._read_local_fling_index()
            entries = local.get("entries", []) if isinstance(local.get("entries"), list) else []
            if entries:
                return {
                    "ok": False,
                    "cached": True,
                    "entries": len(entries),
                    "fetched_at": local.get("fetched_at"),
                    "error": str(exc),
                }
            raise

    def _read_local_fling_index(self) -> dict[str, Any]:
        try:
            data = json.loads(self.fling_index_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return data if isinstance(data, dict) else {}

    def _read_local_fling_index_entries(self) -> list[dict[str, Any]]:
        entries = self._read_local_fling_index().get("entries", [])
        return [entry for entry in entries if isinstance(entry, dict)] if isinstance(entries, list) else []

    def _compiled_local_search_records(self) -> list[dict[str, Any]]:
        try:
            index_stat = self.fling_index_path.stat()
        except OSError:
            return []
        try:
            translations_stat = self.title_translations_path.stat()
            translations_signature = (translations_stat.st_mtime_ns, translations_stat.st_size)
        except OSError:
            translations_signature = (-1, -1)

        signature = (
            index_stat.st_mtime_ns,
            index_stat.st_size,
            *translations_signature,
        )
        if self._compiled_search_signature == signature:
            return self._compiled_search_records

        translations = self._read_title_translations()
        translation_lookup = _translation_terms_lookup(translations)
        records: list[dict[str, Any]] = []
        for entry in self._read_local_fling_index_entries():
            translation_terms = _translation_terms_from_lookup(entry, translation_lookup)
            search_terms = [
                str(entry.get("game_name") or ""),
                str(entry.get("trainer_name") or ""),
                str(entry.get("custom_name_en") or ""),
                str(entry.get("custom_name_zh") or ""),
                *translation_terms,
            ]
            search_terms = list(dict.fromkeys(term for term in search_terms if term))
            records.append(
                {
                    "entry": entry,
                    "match_terms": tuple(_compile_search_term(term) for term in search_terms),
                    "fuzzy_terms": tuple(
                        dict.fromkeys(
                            term
                            for term in [
                                str(entry.get("game_name") or ""),
                                str(entry.get("trainer_name") or ""),
                                *translation_terms,
                            ]
                            if term
                        )
                    ),
                }
            )

        self._compiled_search_signature = signature
        self._compiled_search_records = records
        return records

    def _read_title_translations(self) -> list[dict[str, Any]]:
        try:
            data = json.loads(self.title_translations_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        entries = data.get("entries", data) if isinstance(data, dict) else data
        return [entry for entry in entries if isinstance(entry, dict)] if isinstance(entries, list) else []

    def list_trainers(self) -> list[dict[str, Any]]:
        trainers: list[dict[str, Any]] = []
        translations = self._read_title_translations()
        for info_path in self.download_dir.glob("*/trainer_info.json"):
            try:
                info = json.loads(info_path.read_text(encoding="utf-8"))
                info["trainer_dir"] = str(info_path.parent)
                info["game_aliases"] = _game_aliases_for_entry(info, translations)
                trainers.append(info)
            except (OSError, json.JSONDecodeError):
                continue
        return sorted(trainers, key=lambda item: item.get("trainer_name", "").lower())

    def download(self, entry: dict[str, Any], locale: str = "en") -> dict[str, Any]:
        self.binding_registry.list()
        auth = self.mirror.fling_download_url(entry)
        with tempfile.TemporaryDirectory(prefix="game-cheats-deck-") as tmp:
            temp_dir = Path(tmp)
            archive = temp_dir / self._download_filename(entry, auth)
            self._fetch(auth["url"], archive)
            if auth.get("sha256") and _sha256(archive) != auth["sha256"]:
                raise ValueError("downloaded file failed sha256 verification")

            original_trainer_name = str(
                entry.get("original_trainer_name")
                or entry.get("trainer_name")
                or entry["game_name"]
            )
            trainer_name = _localized_trainer_name(entry, locale, self._read_title_translations())
            trainer_dir = self.download_dir / _safe_name(trainer_name)
            staging_dir = Path(
                tempfile.mkdtemp(
                    prefix=".game-cheats-deck-install-",
                    dir=self.download_dir,
                )
            )
            backup_dir = self.download_dir / f".{trainer_dir.name}.backup-{uuid.uuid4().hex}"
            try:
                staged_trainer_path = self._install_payload(archive, staging_dir)
                relative_trainer_path = staged_trainer_path.relative_to(staging_dir)
                final_trainer_path = trainer_dir / relative_trainer_path
                info = {
                    **entry,
                    "trainer_name": trainer_name,
                    "trainer_path": str(final_trainer_path),
                    "installed_at": self._now(),
                }
                info.pop("original_trainer_name", None)
                info.pop("display_locale", None)
                if trainer_name != original_trainer_name:
                    info["original_trainer_name"] = original_trainer_name
                    info["display_locale"] = "zh-CN"
                self._write_info(staging_dir, staged_trainer_path, info)
                registry_snapshot = self.binding_registry.snapshot()
                try:
                    self.binding_registry.register_new_trainer(str(entry["id"]))
                except Exception as registry_error:
                    self._restore_registry_snapshot(registry_snapshot, registry_error)
                    raise
                try:
                    self._activate_staged_install(staging_dir, trainer_dir, backup_dir)
                except Exception as activation_error:
                    self._restore_registry_snapshot(registry_snapshot, activation_error)
                    raise
                return info
            except Exception:
                if staging_dir.exists():
                    self._remove_install_tree(staging_dir, "staging")
                raise

    def _restore_registry_snapshot(self, snapshot: bytes, original_error: Exception) -> None:
        try:
            self.binding_registry.restore_snapshot(snapshot)
        except Exception as rollback_error:
            raise RuntimeError(
                f"trainer install failed and binding registry rollback failed: {rollback_error}"
            ) from original_error

    def _remove_install_tree(self, path: Path, label: str) -> None:
        try:
            shutil.rmtree(path)
        except OSError as exc:
            raise RuntimeError(f"{label} cleanup failed for {path}: {exc}") from exc

    def _activate_staged_install(self, staging_dir: Path, trainer_dir: Path, backup_dir: Path) -> None:
        moved_existing = False
        if trainer_dir.exists():
            os.replace(trainer_dir, backup_dir)
            moved_existing = True
        try:
            os.replace(staging_dir, trainer_dir)
        except Exception:
            if moved_existing and not trainer_dir.exists() and backup_dir.exists():
                os.replace(backup_dir, trainer_dir)
            raise

        if not moved_existing:
            return
        try:
            self._remove_install_tree(backup_dir, "backup")
        except RuntimeError as cleanup_error:
            rollback_errors: list[str] = []
            try:
                self._remove_install_tree(trainer_dir, "new trainer rollback")
            except RuntimeError as exc:
                rollback_errors.append(str(exc))
            if not trainer_dir.exists() and backup_dir.exists():
                try:
                    os.replace(backup_dir, trainer_dir)
                except OSError as exc:
                    rollback_errors.append(f"previous trainer restore failed: {exc}")
            if rollback_errors:
                raise RuntimeError(
                    f"backup cleanup failed and rollback was incomplete: {'; '.join(rollback_errors)}"
                ) from cleanup_error
            raise RuntimeError("backup cleanup failed; previous trainer restored") from cleanup_error

    def delete_trainer(self, trainer_id: str) -> bool:
        for info in self.list_trainers():
            if info.get("id") == trainer_id:
                trainer_dir = Path(info["trainer_dir"])
                registry_snapshot = self.binding_registry.snapshot()
                self.binding_registry.forget_trainer(trainer_id)
                try:
                    shutil.rmtree(trainer_dir)
                    if trainer_dir.exists():
                        raise RuntimeError(f"trainer directory still exists after deletion: {trainer_dir}")
                except Exception as deletion_error:
                    try:
                        self.binding_registry.restore_snapshot(registry_snapshot)
                    except Exception as rollback_error:
                        raise RuntimeError(
                            f"trainer deletion failed and registry rollback failed: {rollback_error}"
                        ) from deletion_error
                    raise
                return True
        return False

    def _fetch(self, url: str, destination: Path) -> None:
        _require_official_fling_url(url)
        req = urllib.request.Request(url, headers={"user-agent": USER_AGENT})
        try:
            with _open_validated_redirects(req, 60, _require_official_fling_url, **_urlopen_kwargs(url)) as response:
                raw_length = response.headers.get("Content-Length") if hasattr(response, "headers") else None
                if raw_length is not None:
                    try:
                        content_length = int(raw_length)
                    except (TypeError, ValueError):
                        raise ValueError("download response has invalid Content-Length") from None
                    if content_length < 0 or content_length > MAX_DOWNLOAD_BYTES:
                        raise ValueError("download exceeds 512 MiB limit")

                written = 0
                with destination.open("wb") as file:
                    while True:
                        chunk = response.read(COPY_CHUNK_BYTES)
                        if not chunk:
                            break
                        written += len(chunk)
                        if written > MAX_DOWNLOAD_BYTES:
                            raise ValueError("download exceeds 512 MiB limit")
                        file.write(chunk)
        except Exception:
            destination.unlink(missing_ok=True)
            raise

    def _download_filename(self, entry: dict[str, Any], auth: dict[str, Any]) -> str:
        for candidate in (entry.get("object_key"), auth.get("url"), entry.get("id")):
            if not candidate:
                continue
            path = urlparse(str(candidate)).path or str(candidate)
            name = Path(path).name
            if Path(name).suffix:
                return name
        extension = entry.get("extension")
        return f'{entry["id"]}{extension if extension else ""}'

    def _install_payload(self, payload: Path, trainer_dir: Path) -> Path:
        suffix = payload.suffix.lower()
        if suffix == ".zip":
            try:
                with zipfile.ZipFile(payload) as archive:
                    self._extract_zip(archive, trainer_dir)
                return self._find_launchable(trainer_dir)
            except zipfile.BadZipFile:
                if _is_windows_executable(payload):
                    return self._copy_launchable_payload(payload, trainer_dir, ".exe")
                raise ValueError("downloaded payload is not a valid zip archive") from None
        if suffix == ".rar":
            self._extract_rar(payload, trainer_dir)
            return self._find_launchable(trainer_dir)
        if suffix in TRAINER_EXTENSIONS:
            return self._copy_launchable_payload(payload, trainer_dir)
        raise ValueError(f"unsupported trainer payload: {payload.name}")

    def _extract_zip(self, archive: zipfile.ZipFile, trainer_dir: Path) -> None:
        members = archive.infolist()
        if len(members) > MAX_ARCHIVE_MEMBERS:
            raise ValueError("archive exceeds 4096 member limit")
        if sum(member.file_size for member in members) > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
            raise ValueError("archive exceeds 2 GiB uncompressed limit")

        validated: list[tuple[zipfile.ZipInfo, Path]] = []
        for member in members:
            destination = _validated_member_destination(trainer_dir, member.filename)
            unix_mode = member.external_attr >> 16
            file_type = stat.S_IFMT(unix_mode)
            if file_type and file_type not in (stat.S_IFREG, stat.S_IFDIR):
                raise ValueError(f"archive contains symlink or special file: {member.filename}")
            validated.append((member, destination))

        extracted_bytes = 0
        for member, destination in validated:
            if member.is_dir() or stat.S_IFMT(member.external_attr >> 16) == stat.S_IFDIR:
                destination.mkdir(parents=True, exist_ok=True)
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(member, "r") as source, destination.open("wb") as target:
                while True:
                    chunk = source.read(COPY_CHUNK_BYTES)
                    if not chunk:
                        break
                    extracted_bytes += len(chunk)
                    if extracted_bytes > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                        raise ValueError("archive exceeds 2 GiB uncompressed limit")
                    target.write(chunk)

    def _copy_launchable_payload(
        self,
        payload: Path,
        trainer_dir: Path,
        forced_extension: str | None = None,
    ) -> Path:
        target_name = payload.name
        if forced_extension:
            target_name = payload.with_suffix(forced_extension).name
        target = trainer_dir / target_name
        shutil.copyfile(payload, target)
        return target

    def _extract_rar(self, payload: Path, trainer_dir: Path) -> None:
        tools = self._rar_tools(payload, trainer_dir)
        if not tools:
            raise RuntimeError("safe RAR listing and extraction requires 7z or 7zz on SteamOS")

        failures: list[str] = []
        tool_environment = _external_tool_environment()
        for list_command, extract_command, listing_kind in tools:
            try:
                listed = subprocess.run(
                    list_command,
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    env=tool_environment,
                )
                members = self._parse_rar_listing(listed.stdout, listing_kind)
                self._validate_rar_members(members, trainer_dir)
                subprocess.run(
                    extract_command,
                    check=True,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    env=tool_environment,
                )
                self._validate_extracted_tree(trainer_dir)
                return
            except subprocess.CalledProcessError as exc:
                tool = Path((exc.cmd or list_command)[0]).name
                details = _decode_process_output(exc.stderr) or _decode_process_output(exc.stdout)
                failures.append(f"{tool} exited {exc.returncode}: {details}".strip())
            except ValueError:
                raise
        raise RuntimeError("RAR extraction failed: " + "; ".join(failures))

    def _rar_tools(self, payload: Path, trainer_dir: Path) -> list[tuple[list[str], list[str], str]]:
        tools: list[tuple[list[str], list[str], str]] = []
        seen: set[str] = set()
        for tool in ("7z", "7zz"):
            extractor = shutil.which(tool)
            if not extractor or extractor in seen:
                continue
            seen.add(extractor)
            name = Path(extractor).name.lower()
            if name.startswith("7z"):
                tools.append((
                    [extractor, "l", "-slt", "--", str(payload)],
                    [extractor, "x", "-y", f"-o{trainer_dir}", "--", str(payload)],
                    "7z-slt",
                ))
        return tools

    def _parse_rar_listing(self, output: bytes | str | None, kind: str) -> list[dict[str, str]]:
        text = _decode_process_output(output)
        if not text:
            raise ValueError("RAR listing output is empty or unsafe")
        if kind != "7z-slt" or "----------" not in text:
            raise ValueError("RAR listing output is unknown or unsafe")

        records: list[dict[str, str]] = []
        body = text.split("----------", 1)[1].strip()
        for block in re.split(r"\r?\n\s*\r?\n", body):
            fields: dict[str, str] = {}
            for line in block.splitlines():
                if " = " in line:
                    key, value = line.split(" = ", 1)
                elif line.endswith(" ="):
                    key, value = line[:-2], ""
                else:
                    raise ValueError("RAR listing output is unknown or unsafe")
                if key in fields:
                    raise ValueError("RAR listing output is unknown or unsafe")
                fields[key] = value
            if not fields.get("Path"):
                raise ValueError("RAR listing output is unknown or unsafe")
            records.append(fields)
        return records

    def _validate_rar_members(self, members: list[dict[str, str]], trainer_dir: Path) -> None:
        if len(members) > MAX_ARCHIVE_MEMBERS:
            raise ValueError("archive exceeds 4096 member limit")
        known_size = 0
        for fields in members:
            name = fields["Path"]
            _validated_member_destination(trainer_dir, name)
            attributes = fields.get("Attributes")
            folder = fields.get("Folder")
            if not attributes or folder not in ("+", "-"):
                raise ValueError("RAR listing output is unknown or unsafe")
            if (
                "Symbolic Link" in fields
                or "Hard Link" in fields
                or "L" in attributes.upper()
                or attributes[:1].lower() in {"l", "b", "c", "p", "s"}
            ):
                raise ValueError(f"archive contains link or special file: {name}")
            if folder == "+":
                if "D" not in attributes.upper():
                    raise ValueError("RAR listing output is unknown or unsafe")
                continue
            if "D" in attributes.upper() or "Size" not in fields:
                raise ValueError("RAR listing output is unknown or unsafe")
            try:
                size = int(fields["Size"])
            except ValueError:
                raise ValueError("RAR listing output is unknown or unsafe") from None
            if size < 0:
                raise ValueError("RAR listing output is unknown or unsafe")
            known_size += size
        if known_size > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
            raise ValueError("archive exceeds 2 GiB uncompressed limit")

    def _validate_extracted_tree(self, trainer_dir: Path) -> None:
        count = 0
        total = 0
        for path in trainer_dir.rglob("*"):
            count += 1
            if count > MAX_ARCHIVE_MEMBERS:
                raise ValueError("archive exceeds 4096 member limit")
            mode = path.lstat().st_mode
            if stat.S_ISLNK(mode) or not (stat.S_ISREG(mode) or stat.S_ISDIR(mode)):
                raise ValueError(f"archive contains symlink or special file: {path.name}")
            if stat.S_ISREG(mode):
                total += path.stat().st_size
                if total > MAX_ARCHIVE_UNCOMPRESSED_BYTES:
                    raise ValueError("archive exceeds 2 GiB uncompressed limit")

    def _find_launchable(self, folder: Path) -> Path:
        candidates = [
            path
            for path in folder.rglob("*")
            if path.is_file() and path.suffix.lower() in TRAINER_EXTENSIONS
        ]
        if not candidates:
            raise ValueError("downloaded payload does not contain a launchable trainer")
        exe_candidates = [path for path in candidates if path.suffix.lower() == ".exe"]
        return sorted(exe_candidates or candidates, key=lambda path: len(path.parts))[0]

    def _write_info(self, trainer_dir: Path, trainer_path: Path, info: dict[str, Any]) -> None:
        payload = json.dumps(info, ensure_ascii=False, indent=2)
        (trainer_dir / "trainer_info.json").write_text(payload, encoding="utf-8")
        if trainer_path.parent != trainer_dir:
            (trainer_path.parent / "trainer_info.json").write_text(payload, encoding="utf-8")

    def _now(self) -> str:
        from datetime import datetime, timezone

        return datetime.now(timezone.utc).isoformat()
