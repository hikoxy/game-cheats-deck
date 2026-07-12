# Title Translations Design

## Goal

Allow trainer titles to match Chinese search terms while keeping translation provenance explicit and trainer payloads outside the repository.

## Data model

`data/title-translations.json` stores search data rather than executable code:

```json
{
  "entries": [
    {
      "en": "Elden Ring",
      "zh": "艾尔登法环",
      "aliases": ["老头环", "法环"],
      "pinyin": ["aierdengfahuan", "laotouhuan", "fahuan"],
      "source": "manual",
      "status": "verified"
    }
  ]
}
```

- `en` is the normalized lookup title.
- `zh`, `aliases`, and `pinyin` extend search recall.
- `source` records whether data was manually curated, imported from supplied translation data, or generated.
- `status` distinguishes reviewed data from `needs_review` rows.

## Runtime behavior

The build packages the JSON with the backend. Search matches the English title and the associated Chinese, alias, and pinyin terms. The local index remains searchable offline after it has been created; first-time index population, refresh, and trainer download remain network operations.

## Boundaries

- A translated value is a search alias, not necessarily an official localized title.
- Incorrect data is corrected in the JSON source and verified through tests rather than hard-coded in UI logic.
- The repository contains no trainer executables or archives.
- Local generation does not require credentials, environment-specific paths, hosted infrastructure, or deployment access.

## Reproduction

Follow the local input and builder steps in the maintenance plan, then run:

```sh
python tools/build_title_translations.py --gcm-trainers tmp/titles.json --output data/title-translations.json
python -m pytest -q backend/tests/test_title_translations_builder.py
npm test -- worker/mirror.test.ts
```
