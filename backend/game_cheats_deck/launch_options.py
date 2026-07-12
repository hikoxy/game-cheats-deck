from __future__ import annotations

import posixpath
import shlex


TRAINER_KEYS = {"PROTON_REMOTE_DEBUG_CMD", "PRESSURE_VESSEL_FILESYSTEMS_RW"}


class LaunchOptionsConflictError(RuntimeError):
    pass


def _trainer_path(options: str) -> str | None:
    value = next(
        (
            option.get("value", "")
            for option in _parse(options)
            if option["type"] == "env" and option["key"] == "PROTON_REMOTE_DEBUG_CMD"
        ),
        "",
    )
    while len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        value = value[1:-1]
    return value.replace("\\'", "'").replace('\\"', '"').replace("\\\\", "\\") or None


def _normalized_path(value: str) -> str:
    return value.replace("\\", "/")


def _parse(options: str) -> list[dict[str, str]]:
    before, sep, after = options.partition("%command%")
    parsed: list[dict[str, str]] = []
    for token in shlex.split(before):
        if "=" in token and token.split("=", 1)[0].replace("_", "A").isalnum():
            key, value = token.split("=", 1)
            parsed.append({"type": "env", "key": key, "value": value})
        else:
            parsed.append({"type": "pre_cmd", "key": token})
    if sep:
        for token in shlex.split(after):
            parsed.append({"type": "flag_args", "key": token})
    return parsed


def _raw_tokens(options: str) -> list[str]:
    tokens: list[str] = []
    start: int | None = None
    quote: str | None = None
    index = 0
    while index < len(options):
        char = options[index]
        if start is None:
            if char.isspace():
                index += 1
                continue
            start = index
        if char == "\\" and quote != "'" and index + 1 < len(options):
            index += 2
            continue
        if char in {"'", '"'}:
            if quote is None:
                quote = char
            elif quote == char:
                quote = None
        if char.isspace() and quote is None:
            tokens.append(options[start:index])
            start = None
        index += 1
    if start is not None:
        tokens.append(options[start:])
    return tokens


def bind_trainer_launch_options(
    current_options: str,
    trainer_path: str,
    owned_trainer_path: str | None = None,
) -> str:
    existing_keys = {option["key"] for option in _parse(current_options)} & TRAINER_KEYS
    if existing_keys:
        current_path = _trainer_path(current_options)
        if (
            not current_path
            or not owned_trainer_path
            or _normalized_path(current_path) != _normalized_path(owned_trainer_path)
        ):
            raise LaunchOptionsConflictError(
                "launch options are already managed by CheatDeck or a manual configuration"
            )
    escaped_trainer_path = (
        trainer_path.replace("\\", "\\\\").replace("'", "\\'").replace('"', '\\"')
    )
    trainer_dir = escaped_trainer_path.rsplit("/", 1)[0] if "/" in escaped_trainer_path else "."
    before, command, after = current_options.partition("%command%")
    kept_before = [
        token
        for token in _raw_tokens(before)
        if token.partition("=")[0] not in TRAINER_KEYS or "=" not in token
    ]
    trainer_options = [
        f'PROTON_REMOTE_DEBUG_CMD="\'{escaped_trainer_path}\'"',
        f'PRESSURE_VESSEL_FILESYSTEMS_RW="{trainer_dir}"',
    ]
    parts = [*trainer_options, *kept_before, "%command%"]
    if command:
        parts.extend(_raw_tokens(after))
    return " ".join(parts)


def unbind_trainer_launch_options(current_options: str, owned_trainer_path: str) -> str:
    current_path = _trainer_path(current_options)
    if not current_path or _normalized_path(current_path) != _normalized_path(owned_trainer_path):
        raise LaunchOptionsConflictError("GC Deck binding record does not match launch options")
    before, command, after = current_options.partition("%command%")
    kept_before = [
        token
        for token in _raw_tokens(before)
        if token.partition("=")[0] not in TRAINER_KEYS or "=" not in token
    ]
    parts = [*kept_before]
    if command:
        parts.append(command)
        parts.extend(_raw_tokens(after))
    result = " ".join(parts).strip()
    return "" if result == "%command%" else result
