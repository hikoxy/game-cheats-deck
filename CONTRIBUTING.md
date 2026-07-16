# Contributing

Contributions should keep the project narrow: SteamOS game-mode delivery through Decky, single-player/offline use, no telemetry, and no hosted trainer binaries.

## Development

Use Node.js 22 and Python 3.12. Fork the repository, create a focused branch, and run:

```sh
npm ci
npm test
npm run typecheck
python -m pytest -q
npm audit --omit=dev
npm run build
npm run package
python tools/verify_release.py release/game-cheats-deck-v0.1.2.zip
```

Add a failing regression test before changing executable behavior. Keep generated archives, real configuration, credentials, deployment state, trainer payloads, caches, and device logs out of commits.

## Pull requests

Explain the user problem, why the change solves the root cause, compatibility impact, and exact verification performed. Do not claim on-device behavior without real Steam Deck evidence. Do not attach trainer executables or archives. Security vulnerabilities must follow [SECURITY.md](SECURITY.md), not a public pull request.
