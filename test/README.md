# test fixtures — golden-test inputs

Real (copied) files for golden tests of `find_code_usage` and `get_codeblock`.
Each language set is a **connected chain**: at least one real cross-file link, so the
scanners have something to resolve. Expected outputs get recorded as golden files and the
counts are hand-verified (oracle = human finger-count, not the code's author).

Run with `--project-root test/<set>`.

## Sets & the known links

- **pythonSRC/backends/** — memohood `_engine/backends/` package.
  Links: `__init__.py` re-exports from `_http.py` / `resolve.py` / `chat.py` /
  `embed_driver.py` / `rerank_driver.py`; the drivers also import from `_http.py`.
  Good for: downstream (who uses `_http`), incoming (what `__init__` pulls), levels/outline.

- **tsSRC/src/** — subset of `ts-prune`.
  Links: `runner.ts` imports `analyze` from `analyzer.ts`; `analyzer.ts` imports from
  `configurator.ts`, `constants.ts`, `util/*.ts`, `utils/common.ts`.

- **tsSRC2/core/** — the `v4/core` package of **zod** (dense internal graph; ESM/NodeNext
  `import … from "./x.js"` specifiers that resolve to `.ts` files; barrel `index.ts` with
  `export * from "./x.js"` re-exports). Realistic TS fixture: `util.ts` consumed by 8
  siblings. Exercises `.js`-specifier resolution and (future) TS outline / facade re-exports.

- **csharpSRC/Core/** — `CoreSharp` pair (two namespaces under `AndreasReitberger.Core.*`;
  C# resolves by namespace, not path). Link: `GlobalStopWatchInstance.cs` uses `IGlobalStopWatch`.

- **csharpSRC2/Core/** — the `Core/` cluster of **SwarmUI** (7 files, one `namespace
  SwarmUI.Core`; `ExtensionsManager` uses the `Extension` type, etc.). Realistic C#:
  public types with members and modifiers, and same-namespace type usage that has NO
  `using` line — the case that makes C# "who uses this" a type-name question, not an
  import one. Big multi-type file: `Settings.cs` (34 types → nested-member attribution).

- **unitySRC/Services/** — **Unity** clusters:
  - `Analytics/` (7 files) — DI/adapter: interface `IAnalyticsAdapter` implemented by 3
    adapters in a CHILD namespace (`…Analytics.Adapters`) that see the parent type with no
    `using`, plus `AnalyticsService : IAnalyticsService`. Third C# visibility case —
    descendant-namespace sees ancestor types (interface→implementations = 4 consumers).
  - `Input/InputContext.cs` (**79KB**, generated Input System) — deeply nested `@`-verbatim
    partial class + nested structs/interfaces. Big-file stress: regex vs tree-sitter diverge
    on member count (regex under-reports on generated nesting) — the concrete case for the
    optional tree-sitter backend. `Map/` (MapService 19KB + `IMapService`).

- **cppSRC/** — **llama.cpp** (ggml backend layer) at upstream `7fee17846`, files WHOLE with the real
  folder layout + own `__HQ/tools/CONFIG__TOOLS.py` (`CPP_INCLUDE_DIRS`/`CPP_STRIP_MACROS`/`CPP_PAIRS`).
  `#ifdef GGML_USE_*`-guarded includes, edges leaving the fixture, a transitive-only path impl→header,
  a build-generated missing header. Links and counts: `cppSRC/README.md` (Plan08).

- **multirootSRC/** — a small SYNTHETIC C++ tree (`core/include/lab/*.hpp`, `core/src/*.cpp`,
  `core/tools/gen.cpp`), the SECOND source root of `test_multi_root.py` (REQ-025: several named
  roots in one HQ; the main root there is a copy of `pythonSRC/`). Links: `multirootSRC/README.md`.

- **mdSRC/** — memohood cards (`capture.py.md`, `cli.py.md`). No import links (Markdown);
  for `get_codeblock` heading sections / `--outline` (the canonical "pull `## Public API`" case).

## Running the checks

```bash
py test/check.py            # full grouped report (for human review)
py test/check.py --fails    # only mismatches + summary (quick regression run)
```

- **`expected.py` is the ORACLE** — the values a human verified by hand. Grouped by
  fixture/case: `LEVELS` = `(line, expected_level, snippet)` per file; `IMPORTS` =
  `{consumer/source file: [symbols]}` per case. **Edit the numbers there if wrong** — that
  is where a bug in the tools shows up (expected ≠ reality).
- `check.py` runs the live tools over the fixtures and compares to `expected.py`
  (exit 1 on any mismatch). A change in tool behavior → a FAIL naming the exact
  file/line/case, so the cause is easy to find.
- Golden was seeded from current output; **verify the counts by finger** (e.g. "chat.py
  really uses 4 symbols of `_http`", "line 140 really sits 4 levels deep").

## C/C++ — `test_cpp.py`

```bash
py test/test_cpp.py            # dots + summary
py test/test_cpp.py --fails    # only failures
```

Self-checking asserts over `cppSRC/` (Plan08): `#if` condition tagging (guards, `#elif`/`#else`
chains, `#if 0`, computed includes), include resolution (own dir / `CPP_INCLUDE_DIRS` / not in
tree / external / unique suffix / ambiguous), declarations (macro variants, export-macro
stripping, the second parse that rescues `ggml-vulkan.cpp`), `entry_key`, the stamped card
(Kind `conditional(...)`, `## Build facts`), merge + validate, zone `--all --path`, graph
`--flags`. Needs `tree-sitter-cpp`.

## Fuzz sweep — `sweep_invariants.py`

`check.py` verifies hand-picked lines. `sweep_invariants.py` does the opposite: it pokes
**every non-blank line** of **every file** in a tree through `get_blocks` (ladder mode) and
flags any result that breaks a structural invariant. It found four ballooning bugs in the
indentation heuristic that only surfaced on real code (hanging-indent signatures,
comprehension `for`/`if`, soft-keyword `match =`, brackets inside string literals).

```bash
py test/sweep_invariants.py                       # default: sweep test/ fixtures (must be 0 HIGH)
py test/sweep_invariants.py "Y:\path\to\SRC"      # stress a real tree
py test/sweep_invariants.py FILE --show 40        # verbose: list up to 40 actionable violations
py test/sweep_invariants.py DIR --show-info       # also itemize SIBLING/EMPTY (noisy, for debugging the sweep itself)
py test/sweep_invariants.py DIR --step 3          # sample every 3rd line (huge trees)
py test/sweep_invariants.py DIR --max-lines 800   # cap lines checked per file
py test/sweep_invariants.py --file F --write-level  # eyeball ONE file (see below)
py test/sweep_invariants.py DIR --check-query       # also validate get_codeblock(query=True) (see below)
```

- **`--check-query`** — a DIFFERENT, deeper check: everything above only pokes `get_blocks()`'s
  raw ladder (ranges/levels). This additionally calls `get_codeblock(path, line, query=True)` —
  the CORE API `--query` (and, soon, other tools) actually calls — and verifies its returned
  TEXT really contains the probed line's real content at the right row. Exercises `resolve()`
  (the invariant #8 ambiguity climb) and the text slice, neither of which the ladder checks
  touch. Reported as `QUERY` (HIGH). Off by default — roughly 2x slower (one extra full API
  call, including its own file read, per line) — turn it on when you want the deeper check.

- **Eyeball review — `--file` + `--write-level`**: when the sweep reports 0 findings but you
  still want to look with your own eyes, `--file F` scopes the run to exactly that one file, and
  `--write-level` writes an annotated copy to `test/LEVELMAP_<basename>.txt` (always here, next
  to this script — never next to the source, so there's nothing to hunt for afterwards). Every
  line gets a fixed `NN<flag>| ` prefix: `NN` is the real nesting depth (right-aligned, 2 digits
  — depth never realistically hits 100), `<flag>` is `*` on a `SIBLING` line (two blocks
  legitimately meet here, e.g. `} else {` — expected, not a bug) or `!` on anything worse
  (`CONTAIN`/`RANGE`/`LEVEL`). Scanning the number column shows nesting depth tracking the
  source's own indentation at a glance; `*`/`!` point straight at the lines actually worth a
  second look, without reading every number. Delete the `LEVELMAP_*.txt` files when done —
  they're scratch output, not part of the fixture set.

- **What it checks** (per line): `CONTAIN` (HIGH) — a rung must span the line (invariant #7);
  `RANGE` (HIGH) — outer rung must span the inner — a real containment/bounds bug; `CRASH`/`OPEN`
  (HIGH); `LEVEL` (LOW) — ranges nest but levels don't strictly increase (try/catch
  sibling-wrapper quirk, cosmetic); `SIBLING` (INFO) — same level, no nesting, but the two rungs
  meet EXACTLY at the hit line (`} else {`, `} catch (e) {`) — both legitimately touch the line,
  this is invariant #8 (the shared-brace-boundary is inherently ambiguous, not a bug); `EMPTY`
  (INFO); `QUERY` (HIGH, only with `--check-query`) — see above.
- **Default output only itemizes HIGH/LOW** (the actionable findings) — `SIBLING`/`EMPTY` are
  expected structural noise on any real codebase full of `if/else`, and would otherwise bury real
  bugs under a wall of text. Pass `--show-info` to see them itemized when debugging the sweep itself.
- **Exit code 1 iff any HIGH** — usable as a regression gate. Blank lines are skipped on
  purpose (a blank between blocks legitimately belongs to no block).
- **Speed**: the `.py` path is ~O(lines) per line (no parser), so giant files are slow even
  though the sweep memoizes parse/scan work — reach for `--step` / `--max-lines` on big trees.
- **When it finds something**: it prints `file → line → the offending rung ranges`. Reproduce
  with `get_codeblock.py --file F --line N`, look at the source, fix the handler, then add a
  minimal case to `pythonSRC/hanging_sig.py` (or the relevant `<lang>SRC` fixture) + `expected.py`
  so the oracle guards it forever.

## Provenance
Copied from memohood (own), ts-prune (MIT), zod (MIT), CoreSharp, SwarmUI (MIT), a Unity project — for local test fixtures only.
