# Title Translations Maintenance Plan

## Goal

Maintain reproducible Chinese title-search data without embedding trainer payloads or environment-specific deployment details.

## Data flow

1. Collect public or contributor-supplied English game titles in a local JSON file.
2. Optionally supply an English-to-Chinese translation JSON file in the Game Cheats Manager translation shape.
3. Run the local builder to generate `data/title-translations.json`.
4. Review rows marked `needs_review`; generated names are search aliases, not claims of official localization.
5. Run the builder tests and the complete test suites before committing a data update.

## Local reproducible example

Create `tmp/titles.json`:

```json
[
  {"game_name": "Elden Ring"},
  {"game_name": "Black Myth: Wukong"}
]
```

Generate the table from repository-local input:

```sh
python tools/build_title_translations.py \
  --gcm-trainers tmp/titles.json \
  --output data/title-translations.json
```

The optional `--upstream-translations path/to/translations.json` argument may be repeated for locally supplied translation data. The optional `--extra-title "Game Name"` argument adds a title without an input file. Network-backed discovery flags are not required for a reproducible local build.

## Verification

```sh
python -m pytest -q backend/tests/test_title_translations_builder.py
npm test -- worker/mirror.test.ts
python -m pytest -q
```

Review the resulting diff for unexpected title deletion, duplicate normalized titles, incorrect aliases, and any `needs_review` rows before committing.
