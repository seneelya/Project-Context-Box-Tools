# validate_cards

Validates cards against the `CARD_FORMAT.py` contract. Lean output that **coaches the author**;
exit 1 on any problem (so it gates in a loop). Independent of `make_interface_card.py`.

**Target:** `validate_cards.py [--cards-dir P] [--project-root P]` 
`--project-root` not given -> implicitly `CONFIG__TOOLS.PROJECT_ROOT` of this tool's own `__HQ` (must exist; missing config -> refuses, never a silent cwd; a RELATIVE value must still contain this tool). `@` -> same, explicit, unchecked. Literal path -> as given. Cards: `--cards-dir` > `CONFIG__TOOLS.MAP_DIR` (relative to `__HQ`) > `<root>/__map/`; an explicit `--project-root` always means `<root>/__map/` (Vision08).

**Several roots (REQ-025, `CONFIG__TOOLS.PROJECT_ROOTS`):** no `--project-root` -> every root, each card checked against its own root (orphans/pending too); cards of a non-default root are listed as `name:path` and live in `<MAP_DIR>/<name>/`; a `name:path` reference in File Path / Runtime seams Target resolves in that root. `--project-root @` = the default root alone, `@name` = that root alone.

## Quick use
```
validate_cards.py                                           # cards from config (MAP_DIR), root from config
validate_cards.py --project-root <R>                        # a foreign project -> <R>/__map
validate_cards.py --cards-dir path/__map --project-root <R> # custom cards dir
```

## Checks (per card)

* **H1 == file name** (legacy `# name — summary` flagged: move the summary to its own line);
* **summary** (first non-empty line after H1) not empty (a blank line after the heading is fine);
* **all H2 sections** from `H2_SECTIONS` present (non-canonical / other-language headings flagged
  to migrate via `canon()`);
* **`In-Project Dependencies`** = `(none)` or a table with `DEPS_COLUMNS`; every `File Path`
  resolves to an existing card (else error);
* **`Public API`** = `(none)` or ≥1 H3, or the `API: in source — …` marker (1.3.0 — the named source
  must exist, the family table has columns `Family | Decls | Lines | Used from (by folder)`); private `_x` in Public API forbidden (except `Re-exports`);
* **orphans** (with `--project-root`) — a card whose source no longer exists;
* **`Runtime seams`** (optional — not in `H2_SECTIONS`, absence is never flagged): each row's
  `Kind`/`Shape` must be one of `CARD_FORMAT`'s closed vocabularies (typo = error); `Target`
  that looks like a project path (has a `/` or a known source extension, and isn't a
  `scheme://` URL) resolves like a `File Path` — pending if the source exists without a card
  yet, error if neither exists. Free text that doesn't look path-like (an external binary, a
  bus name, a URL) is never resolved and never an error — just not an edge. Kind `twin` (1.5.0) =
  the same logic written twice (a CPU function and its shader).
* **`Other`** (optional, 1.5.0) — free text, not checked; its absence is never flagged.
* **`Why for importers:`** (optional, 1.6.0, under the summary) — never taken for the summary;
  flagged when empty / a directive, or written twice.

Green = done. Used both by the card author (self-check) and by an auditor (see `Guide__AuditCards`).
