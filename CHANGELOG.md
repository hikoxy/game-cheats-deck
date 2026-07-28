# Changelog

## Unreleased

## [0.1.3] - 2026-07-28

- Localize trainer names in exact results, typo candidates, newly downloaded library entries, and install directories when the GC Deck interface language is Simplified Chinese, matching the reference project's naming behavior without modifying trainer executables.
- Add the final Decky-native double-module plugin icon and black-background project avatar assets.
- Use native full-width Decky controls on the manual search page, remove the unrelated unbind action there, and shorten the Chinese refresh action to “刷新列表”.
- Clear verified binding records before deleting trainer files so the backend safety check no longer blocks valid deletions.

## [0.1.2] - 2026-07-17

- Replace flat substring search with a precompiled, tiered matcher for exact titles, phrases, acronyms, short whole words, static pinyin aliases, and typo candidates while rejecting conflicting series numbers.
- Match current Simplified Chinese, Traditional Chinese, Japanese, and pinyin regional titles across the Yakuza / Like a Dragon series, including full-width-number variants.

## [0.1.1] - 2026-07-14

- Automatically bind a trainer to the current game after a successful download from either the game results or manual search page.
- Remove the redundant Proton launch instruction from the successful binding status message.

All notable changes to this project are documented here.

## [0.1.0] - 2026-07-13

### Added

- Steam game-page integration with current-app routing, manual search, trainer library management, and explicit deletion confirmation.
- Chinese title aliases and fuzzy candidate suggestions for local search recall.
- Guarded ZIP/RAR extraction, download validation, binding records, backend diagnostics, and local operation logging.
- Public release verification, deterministic ZIP generation, checksums, CI, security policy, contribution guide, and open-source notices.

### Changed

- Hardened binding/unbinding lifecycle behavior and preserved trainer paths containing backslashes and quotes.
- Accepted legitimate empty metadata fields emitted by SteamOS 7-Zip while keeping RAR member validation fail-closed.
- Limited the runtime service to public-source FLiNG metadata and download-link resolution without hosted trainer binaries or authorization tokens.

### Security

- Reject unsafe archive members, oversized payloads, unsupported redirects, nested links/special files, real config, credentials, caches, source maps, and trainer payloads in the plugin release ZIP.
