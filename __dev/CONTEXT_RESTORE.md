# CONTEXT_RESTORE — resuming work on the TOOLS (`__HQ/tools`, its own git)

This file is about the tools and the template only. A downstream project's state (its plans,
tracker, task) lives in that project's `__HQ/` — restore it from there, never from here.

**State (2026-12-26):** in `main`, pushed. REQ-026 accepted (owner checked on Blender: acceptable speed) -> `DONE__`; the rest of Plan15 is optional. Plan15 (REQ-026), part done:
- single warm stamp on Blender 11.8 -> 7.0 s;
- zone `--all` (`editors/transform`, 92 cards) 121 -> 28 s, through `core.bulk_scope`;
- cards byte-identical.
REQ-027 done in code (`graph --file`: card deps on files without cards, `resolve_pending`); accepted, renamed `DONE__REQ-027_…`.
Owner's focus: speed of zones and the graph of a zone (Blender is explored zone by zone), not batch mode.
Plan15 next, by measurement:
- `wants_file` over all ~20k files per card;
- the index by folders (step 4).
Probes (function timers, A/B, fact dumps): `__dev/probes/plan15/`. Handoff: end of Plan15. Lesson: a stdlib sampler thread lies (it samples at GIL releases); measure with function timers (Context §2a).

**State (2026-12-25):** REQ-025 DONE on branch `req-025-multi-root` (not merged, not pushed):
several named source roots in one HQ — `CONFIG__TOOLS.PROJECT_ROOTS` (schema 3), `project_roots.py`,
cards of a root R in `<MAP_DIR>/R/`, cross-root refs `R:path` (card-format 1.7.0), get_codeblock
0.13.0. One-root configs behave as before (all tests/golden unchanged). Merged into `main`
(fast-forward), not pushed, not deployed anywhere.
**Next task: `__dev/plans/Plan15__stamp-speed-index.md`** (REQ-026, stamp speed on huge trees,
88 s/card on Blender) — read `__dev/plans/Plan15-Context__stamp-speed.md` FIRST (facts, code lines,
measurements, the owner's per-folder git index idea). REQ-026 is committed with the corrections.

**State (2026-11-25):** REQ-024 DONE in code, get_codeblock 0.12.0: md `--outline` shows a section's
callout note (`reader/analyzers/md_callout.py`, CONTRACT Recipe C — the first Analyzer wired into the
live map). Guides (Doc, DocSearch, Outline): a `> [!info]` note per section is mandatory. Pushed.
REQ-024 renamed `DONE__` (owner accepted). Plan14 steps 1-5 DONE (card-format
1.6.0); step 6 only on a separate go. No next task set: read the tail of `__dev/TRACKER.md` and ask
the owner. Deployed: hermes-filetools (up to Plan14, NOT REQ-024). NOT deployed: contact_lab, sim
(REQ-023, get_codeblock 0.11.0/0.12.0, Plan14, REQ-024). Open requests: REQ-014, REQ-016.
Full sweep (`sweep_invariants.py`) is long (>10 min): run it only before a big commit, not per tweak.

## Read, in order (don't wander the repo)

1. Tail of `__dev/TRACKER.md` — where we are, what just landed.
2. `__dev/DECISIONS.md` — settled choices (one line = choice + why). Don't relitigate.
3. `__dev/Requests/` — `DONE__*` closed, no prefix = open. `__dev/plans/` — open plans (`done/` closed).
4. Touching get_codeblock → `__dev/CONTEXT_RESTORE_TOOLS.md` + `get_codeblock/reader/CONTRACT.md`.
   Touching the card stamp → `make_interface_card__TLDR.md`, `stamp_langs/CONTRACT.md`, `CARD_FORMAT.py`.

Read code with `get_codeblock` (`--outline` -> `--line N --query` / `--name X`), never whole files.

## The repo

Independent git (`__HQ/tools/.git`, remote `Project-Context-Box-Tools`), nested in ProjectStarter and
gitignored by it — commit HERE. `__dev/` (history, visions, plans, requests) and `test/` are not
deployed to projects. `TOOLS.md` routes to every tool; `test/HowTo__Test-*.md` — how to test each.
Deploy to a project: from ProjectStarter `py __dev/deploy_hq.py --target <project> --apply` —
commit this repo FIRST (an unknown blob is reported as CONFLICT).

## State (2026-10-07)

- **get_codeblock 0.11.0** (non-UTF-8 files read as cp1251/cp1252/latin-1, 2026-11-19) — languages: Python, TS/JS/TSX, C#, C/C++/CUDA, CSS/SCSS, Markdown (+ YAML
  frontmatter = `meta:` block), YAML, plain text, shell `.sh`, PowerShell `.ps1`, batch `.bat`,
  GLSL `.glsl .vert .frag .geom .comp .tesc .tese .vs .fs` (supplied capsule1 wheel).
  `--name` (name -> lines -> the existing `--line` render). C/C++ macros cut before parsing,
  recovery after unparsable function bodies. One ext -> language map: `reader.reader.language_for_ext`.
  `get_codeblock/views.py` — every CLI mode as DATA + its renderer (`*_view` / `render_*`,
  `as_text` == CLI stdout) and `block_range` (both ends of a line range snapped to blocks); the CLI
  is parse_args -> view -> render. For callers that want data, not text — never one mega-render.
  Usage stats and a replay of logged calls (guard for refactors): `__dev/usage/`.
- **Card stamp** (`make_interface_card`) — CARD_FORMAT 1.6.0 (`<|fillN|>` directives, Runtime seams
  Kind `twin`, optional `## Other`, optional `Why for importers:` -> importers' `(auto)` Why, Plan14); C/C++ via `stamp_langs/cpp.py` (API families, "API: in source"
  header cards, name anchors instead of line numbers, Why folded by folder); GLSL via
  `stamp_langs/glsl.py` (REQ-021: compile units, call sites and inlined copies, shader <-> host link
  `find_code_usage/glsl_host.py`); `--all --stale`; scan cache `_cache/`. `graph_from_cards --file`
  shows files without cards.
- **Open:** Plan08 step 9 (clangd, needs a Ninja build of the C/C++ test bed); Plan06 (short
  directive markers — directives are already short, plan not formally closed). Open request:
  REQ-014 (markdown section body as one block — paragraphs/lists/fences inside it).
- **Test beds:** `y:\SRC\llama.cpp_mix` (C/C++; zone = its config `STAMP_DIRS`), `hermes-filetools`,
  `memohood` (Python/JS); sweep-only Python trees: `Y:\SRC\rlm`, `Y:\SRC\TRELLIS.2`.

## split_monster (2026-10-10)

Splits monster files: blocks move byte-for-byte past the model; imports / re-exports / appended
`export` lines are generated around them. `split_monster.py` + package `split_langs/` (one module
per language, `CONTRACT.md`), tests `test/test_split_monster.py` (76/0). Read `split_monster__TLDR.md`,
`--help`, and the chronicle at the bottom of `__dev/vision/Vision06__monster-file-split.md` (decisions
and two field trials: `make_interface_card.py` on a copy, and a live JS split of hermes-filetools
`config-pane.js`). Flow: `--investigate` -> `--split ... --out-script move.py` -> `move.py [--apply]
[--check CMD] [--undo]`, `--rebase` when the source changed. Open: `require()`/CommonJS, a compact
`--investigate` for 300+ blocks, a trial on a TS/TSX monster.
Nested blocks (REQ-019, 2026-11-17): a SEPARATE pass into EXISTING files — `--level L` + an anchor
block of the target `--after/--before/--into N`, `place(cXX, after=N, indent, expect)` in the script;
a MECHANICAL move (no imports/names/graph), parse failure = exit 4 without rollback.
`--investigate` (REQ-020): the core of a star family stays, its feeders go together; a class that is
most of the file is listed by member groups with a second-pass command. Acceptance of split_monster
changes = a blind test on Haiku (a scratch project outside the repo; done for Python and Strata C++).
Open: propagation of these changes to the copies (another agent will do it — see TRACKER).

## get_codeblock code review (2026-10-18)

An external review (OpenAI) landed in `__dev/review/` (README, FINDINGS R01–R10, ARCHITECTURE,
VALIDATION, `probe_cases.py`). Fixed this session, each with regression checks and an old-vs-new
check on real sources (Hermes, Strata C++, llama.cpp test tree): R01 multi-line decorators, R04 long
Markdown fences, R05 qualified glob, R06 multi-declarators, R07 `--name` on headings / ast fallback,
R10 empty argv. R09 was decided by the owner differently from the review: an unresolved `--line` is
`Missing: line N — …` with exit 0, exit 1 only when nothing resolved (so `probe_cases.py` still
reports R09 "confirmed" — expected). Status per finding: `__dev/review/STATUS.md`.
R03+R08 fixed next (`064540b`): `get_codeblock/physical_lines.py` is the only line splitter — a line
ends at `\n` and keeps its ending (a lone `\r` is NOT a break: tree-sitter and grep don't count it);
API text is byte-exact, the CLI picture is `\n`-only (CONTRACT invariant #10).
R02 (a reused `Source` mixing two file versions) — NOT fixing, owner's decision: it needs the file
edited mid-call, and then the caller has bigger problems. The re-parse debt (escalate.py) stays a
separate performance item. `reader/CONTRACT.md` cleaned the same day; VERSION 0.9.0. The review is
closed. After any get_codeblock change: run
`vendor/sync_get_codeblock.py` in hermes-filetools and its pytest (`__HQ\tools\hermes-py.cmd -m pytest tests/ -q`).

## Where copies of the tools live (update after a release)

| Project | What | How |
|---|---|---|
| `y:\SRC\llama.cpp_mix` | whole HQ (tools, guides, roles) | `deploy_hq.py --apply` (commit its HQ first) |
| `t:\AgentsWork\hermes-filetools` | whole HQ (tools, guides, START) | `deploy_hq.py --apply` (2026-11-20: 0 CONFLICT; its own `CONFIG__TOOLS.py`, `hermes_python.py`, `hermes-py.cmd` are not template files) |
| `t:\AgentsWork\hermes-filetools\vendor\get_codeblock` | get_codeblock package, shipped inside that plugin | its own `vendor/sync_get_codeblock.py` mirrors a COMMIT of this repo (commit here first); it also UNPACKS `wheels/*.whl` into `vendor/tree_sitter_glsl_spec/` (no install: Hermes rebuilds its venv in a new folder) |
| `y:\AgentsWork\dVOrbitals\sim` | whole HQ (tools, guides, roles) | `deploy_hq.py --apply`; deploy from a clean `git worktree` of the COMMIT when this working copy has uncommitted work; its 8 project-modified HQ docs stay CONFLICT (never `--force`) |
| `t:\AgentsWork\dVOrbitals\dvOrbital__GDD` | get_codeblock only | copy `get_codeblock/`, `get_codeblock.py`, `get_codeblock__*.md`; keep its config |

GLSL binary distribution: keep `wheels/` alongside the tools (Windows x64 and Linux x86_64 glibc >=2.17,
CPython >=3.10); installation is separate, not a common requirements dependency — the refusal message
on a shader prints the exact `pip install` of the shipped wheel for the running Python. Other platforms
build from the pinned source (wheels/README.md). Hermes gets the grammar unpacked into its vendor (above).

Copy = `git ls-files` of this repo minus `__dev/`, `test/`, `CONFIG__TOOLS.py`, `CLONE_TOOLS_HERE.md`;
never delete files in the target. Smoke after a copy: `validate_cards.py`, `get_codeblock --file <x>`.

## Regression (before a commit, not after every edit)

Reference interpreter `T:/AgentsWork/venv/Scripts/python.exe` (3.12, ALL grammars). Another Python
gives `N skipped (grammar missing)` — that is "not checked", not "ok".

```bash
T:/AgentsWork/venv/Scripts/python.exe test/check.py --fails          # 169/0
T:/AgentsWork/venv/Scripts/python.exe test/test_cardstamp.py         # 160/0
T:/AgentsWork/venv/Scripts/python.exe test/run_restamp_fixtures.py   # 21/0
T:/AgentsWork/venv/Scripts/python.exe test/golden_check.py           # 16/16
T:/AgentsWork/venv/Scripts/python.exe test/test_cpp.py               # 150/0
T:/AgentsWork/venv/Scripts/python.exe test/test_name_resolver.py     # 55/0
T:/AgentsWork/venv/Scripts/python.exe test/test_views.py             # 57/0
T:/AgentsWork/venv/Scripts/python.exe test/test_glsl.py              # 6 files / 204 lines / 22 functions + mask adversarial checks (all synthetic)
T:/AgentsWork/venv/Scripts/python.exe test/test_glsl_env.py          # 6 PASS: native missing / legacy / Windows+Linux artifacts / other platform / vendored
T:/AgentsWork/venv/Scripts/python.exe test/test_glsl_stamp.py        # 50/0 GLSL card stamp (REQ-021, synthetic)
T:/AgentsWork/venv/Scripts/python.exe test/test_multi_root.py        # 0 failed: two named roots end to end (REQ-025, temp HQ)
T:/AgentsWork/venv/Scripts/python.exe test/test_listing.py           # 4/4: scandir walk == os.walk, Listing answers == disk (Plan15)
T:/AgentsWork/venv/Scripts/python.exe test/test_bulk_scope.py        # 3/3: --all memo scoped to the run, zone cards == single stamps (Plan15)
T:/AgentsWork/venv/Scripts/python.exe test/sweep_invariants.py --quiet  # all 0 HIGH/LOW (2026-11-19); SIBLING = expected noise
```

`test__replace_in_files.py` 22/22: fixtures are generated as UTF-8 into a temp dir per test and removed
(no copy in the repo any more).

## Gotchas

- Bash heredocs eat backslashes (`\n`, `\b`) — edits with backslashes: Edit/Write or a .py script.
- Bump `get_codeblock/core.py::VERSION` once per session (at the end), not per commit.
- A language plugs in as registry data (`reader/profiles/`, `stamp_langs/`, find_code_usage
  registries), never an `if lang ==` branch. Full wiring list — `reader/CONTRACT.md`, Recipe A.
- Plans / visions that change only tools live here in `__dev/`, not in ProjectStarter.
