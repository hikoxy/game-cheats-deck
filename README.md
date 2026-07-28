# GC Deck

GC Deck is an unofficial Decky Loader plugin for finding, installing, managing, and binding Windows game trainers on SteamOS. It is intended only for single-player games played offline.

> Trainers are third-party Windows executables. They can be unsafe, trigger antivirus detections, break after game updates, or violate a game's terms. Never use this plugin with anti-cheat enabled or in online/multiplayer play. You accept all risk.

![GC Deck running in SteamOS game mode](https://raw.githubusercontent.com/hikoxy/game-cheats-deck/main/docs/screenshots/gc-deck-steamos.jpg)

## Features

- Search the current Steam game or enter a title manually, including supported Chinese title aliases.
- Download trainers from their original public source at the time of use.
- When the interface language is Simplified Chinese, show trainer search results and name newly downloaded trainers and their install directories in Chinese without modifying the original executable.
- Automatically bind a trainer to the current game's Steam launch options after it downloads, while keeping an on-device trainer library.
- Remove a binding cleanly and delete downloaded trainers from the plugin UI.
- No telemetry, analytics, accounts, or hosted trainer binaries.

## Requirements and compatibility

- A Steam Deck（or any device running SteamOS.） and Decky Loader.
- A Windows game running through Proton; native Linux games must be forced to use Proton before binding.
- An existing local index remains searchable offline. First-time index setup, refresh, and trainer downloads require network access to the Worker and upstream source.

Version 0.1.3 has been compatibility-tested only on one ROG Ally on the SteamOS Stable channel. Other devices, SteamOS channels, Proton versions, trainers, and games are not claimed to work.

## Install the release ZIP

1. Download `game-cheats-deck-v0.1.3.zip` and `SHA256SUMS.txt` from this repository's [GitHub release assets](https://github.com/hikoxy/game-cheats-deck/releases).
2. Verify the ZIP checksum before opening it. On SteamOS, run `sha256sum -c SHA256SUMS.txt` in the download directory.
3. In Decky Loader settings, enable Developer Mode, choose **Install Plugin from ZIP**, and select the ZIP without extracting it.
4. Open a Steam game's page, then open **GC Deck** from its context menu.

The release ZIP must contain one top-level `game-cheats-deck/` directory. Do not install ZIPs renamed or repackaged by third-party download sites. If an obsolete installation still uses the old `gcm-decky/` path, remove that old plugin directory before installing GC Deck.

## Upgrade

Verify the new checksum, then install the newer ZIP through Decky's **Install Plugin from ZIP** action. Existing trainers and binding records live in Decky's plugin data directory and should remain, but review each game's launch options after an upgrade.

## Uninstall and remove launch options

Before uninstalling, use GC Deck to unbind every game. Then remove the plugin from Decky Loader's plugin list.

If the plugin is unavailable, open the affected game in Steam, choose **Properties**, and remove only the GC Deck prefix containing `PROTON_REMOTE_DEBUG_CMD` and `PRESSURE_VESSEL_FILESYSTEMS_RW`; keep the game's original launch command and other user options. A leftover prefix can keep Steam pointing at a trainer that no longer exists.

## Logs

Decky writes timestamped plugin logs under `/home/deck/homebrew/logs/game-cheats-deck/`. For loader-level failures, run `journalctl -u plugin_loader`. Logs stay on the device; GC Deck does not transmit telemetry. Review logs before sharing because system paths and game names may be present.

## Trust and network boundary

The repository source and signed-in GitHub release page are the trust boundary for plugin code and release checksums. The plugin's Worker fetches and caches public trainer metadata and resolves a current download URL. The trainer payload is then downloaded from the reported third-party source to the device; this project does not host trainer executables or archives.

Inspect the source, compare the checksum, scan every downloaded file, and prefer trainers obtained from a source you independently trust. Antivirus alerts can be false positives for trainer techniques, but this project cannot determine that a detection is harmless. Do not disable security software globally.

GC Deck is not affiliated with or endorsed by Valve, Decky Loader, Game Cheats Manager, CheatDeck, FLiNG, game publishers, or trainer authors.

## Build and test

Use Node.js 22 and Python 3.12:

```sh
npm ci
npm test
npm run typecheck
python -m pytest -q
npm run build
npm run package
python tools/verify_release.py release/game-cheats-deck-v0.1.3.zip
```

The packager uses sorted entries plus fixed ZIP timestamps and permissions. Two clean builds from the same source should produce the same SHA-256. The verifier replaces `release/SHA256SUMS.txt` with exactly one checksum entry for the public ZIP.

## Why this is not in the Decky store

The project downloads and launches third-party trainer executables, has narrow one-device compatibility evidence, and cannot guarantee the safety or availability of upstream payloads. Manual, checksum-verified installation keeps that risk explicit rather than implying Decky store review or endorsement.

## Security and contributing

Report vulnerabilities privately as described in [SECURITY.md](SECURITY.md). Development setup and contribution rules are in [CONTRIBUTING.md](CONTRIBUTING.md). Release changes are recorded in [CHANGELOG.md](CHANGELOG.md).

## 中文说明

GC Deck 是非官方 Decky 插件，仅建议在单机、离线且关闭反作弊的 Windows 游戏中使用。修改器是第三方可执行文件，可能带来恶意软件、误报、封禁或违反游戏条款的风险；本项目不托管修改器文件、不收集遥测，也不获得 Valve、Decky 或训练器作者背书。

安装时只从本仓库 [GitHub Release](https://github.com/hikoxy/game-cheats-deck/releases) 下载 `game-cheats-deck-v0.1.3.zip` 和 `SHA256SUMS.txt`，先校验 SHA-256，再通过 Decky 开发者模式的 **Install Plugin from ZIP** 安装。卸载前先在插件内解除所有绑定；若插件已不可用，请在 Steam 启动项中只删除包含 `PROTON_REMOTE_DEBUG_CMD` 与 `PRESSURE_VESSEL_FILESYSTEMS_RW` 的 GC Deck 前缀。

界面语言为简体中文时，搜索结果、新下载修改器的显示名与安装目录会自动使用中文，但不会修改上游提供的原始可执行文件。本版本只在一台运行 SteamOS Stable 的 ROG Ally 上验证。已有本地索引时仍可离线搜索；首次建立索引、刷新索引和下载训练器需要网络，并依赖 Worker 与上游来源。已安装文件仍保留在本机。带时间戳的插件日志位于 `/home/deck/homebrew/logs/game-cheats-deck/`，加载器级故障可运行 `journalctl -u plugin_loader` 查看。
