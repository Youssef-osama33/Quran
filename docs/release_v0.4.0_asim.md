# Release Notes — `v0.4.0` (Asim: Hafs & Shu'bah Complete)

This release completes verification of **Imam Asim's two canonical transmissions** across all **114 surahs (6,236 Kufi ayahs / 77,429 word tokens)**:

| Riwaya | Status | Coverage | Verified Entries |
| :--- | :--- | :--- | :--- |
| `hafs_base` (حفص عن عاصم) | Base text verified | 114 / 114 surahs (6,236 ayahs, 77,429 words) | Base reference |
| `shubah` (شعبة عن عاصم) | **100% verified** | 114 / 114 surahs (85 with diffs + 29 exact match) | **639 / 639** (`always`: 637, `waqf_only`: 2) |

## Changes in `v0.4.0`

- Added the two missing pause-only (`waqf_only`) *imalah* entries for Shu'bah from *Ash-Shatibiyyah* bayt `308` (supported by `873`):
  - `20:58:14` (`سُوًى`)
  - `75:36:5` (`سُدًى`)
- Verified every `shubah` entry against `text/hafs_base` and `meta/poems/shatibiyyah.json` (zero `base_text` mismatches, zero `bayt_text` mismatches, zero forbidden Unicode characters, zero duplicate `loc` entries).
- Verified Surah Ar-Rum `30:54` (`ضَعْفٍ / ضَعْفٍ / ضَعْفًا`): per *Ash-Shatibiyyah* `720–721`, Shu'bah reads with *fathah* (`ضَعْف`), matching `text/hafs_base` (so no diff entry is required).
- Recompiled `rendered/shubah/`, `rendered/index.json`, and `meta/review_progress.json`.

## Known Scope Notes

- **Verse counts (`meta/verse_counts.json`):** Kufi total matches `6,236` across all 114 surahs with zero mismatches. `19` unanimous surahs (`differences: []`) remain marked `draft` pending final source citation review: `[82, 83, 85, 87, 88, 90, 92, 93, 94, 95, 100, 102, 104, 105, 108, 109, 110, 111, 113]`.
- **Remaining 18 riwayat:** Unchanged from `v0.3.0-alpha` on `main`. Work-in-progress edits for Group A (`qaloon`, `warsh_azraq`, `bazzi`, `qunbul`, `duri_abu_amr`, `susi`) are preserved separately on branch `wip/group-a` for the upcoming release.
- **Local validation note:** Pure-Python integrity checks ran cleanly; GitHub Actions CI runs `scripts/validate.py` (Pydantic/JSON Schema) and `pytest -v` on push to `main`.
