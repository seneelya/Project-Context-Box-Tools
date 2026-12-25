# TOOLS — Agent Router Directive

**THIS IS NOT DOCUMENTATION. THIS IS YOUR ROUTER.**

When you are working in this project and need to inspect code, understand dependencies, or edit files at scale — **consult this file first**. Treat these rules the same way you treat your built-in tool instructions (read_file, write_file, terminal). They constrain how you work.

---

## ROUTE YOURSELF — Pick Tool by Task

Match your current goal to exactly one path below. Do not guess which tool fits; follow the mapping.

| Your task | Primary tool(s) | Secondary / verification |
|-----------|-----------------|--------------------------|
| "What does this project look like? What depends on what?" | `graph_from_cards` (`--view depth`) | then `--file PATH` for focus slice |
| "I need to work on FILE — give me its context" | `collect_card_bundle FILE --depth 1..2` | then read the bundle, not raw sources |
| "Who uses this file / symbol? What breaks if I change it?" | `find_code_usage --file PATH [--symbol NAME]` | add `--verbose` for line numbers → use with `get_codeblock` |
| "Where in the docs (.md) was this discussed? I don't know the exact words" | `python -m byeori index __HQ && python -m byeori search __HQ "phrase"` (external; not installed → install, see `__HQ/guides/Guide__DocSearch.md`) | open hits with `get_codeblock --file F`; exact names → grep |
| "Show me just this function/class/block around line N" | `get_codeblock --file PATH --outline` (map) → `--line N --query` (text) | use `--level K` to zoom in/out the nesting ladder |
| "Quick glance: what public API does this Python file expose?" | `show_pyfile_api FILE.py` | treat as hint only; verify with raw code when precision matters |
| "Create or refresh a card for FILE" | `make_interface_card FILE --cards-dir <HQ>/__map` (re-run = MERGE, prose kept) | then fill `<|fillN|>` placeholders → run `validate_cards` |
| "Are my cards valid / up-to-date?" | `validate_cards` (format) + `check_cards_freshness` (stale vs source) | fix issues before trusting cards for reasoning |
| "Mass find-and-replace across many files" | `replace_in_files FOLDER MASK -r FIND WITH --dry-run` | add `-m 'EXPR'` guard if context-sensitive; confirm dry-run then run without it |
| "Split a monster file — see its block graph / move named blocks to new files" | `split_monster --file FILE --investigate` (graph, families, starting `--split`); `split_monster --file FILE --split LINE TARGET ... --out-script OUT.py`; `split_monster --rebase OUT.py --write` (re-anchor an old script after the source changed) (`LINE` or `12,34,45` per target; `.md` → `replace`/STUB in script, code → `cut`) | `split_monster__TLDR.md`; edit generated `OUT.py` (STUB, imports), then `python OUT.py` → `--apply` |
| "Do my docs carry their summary callouts? Which sections lack `> [!info]`?" | `check_doc_info <dir|file.md> [--all]` (a block fails when fewer than half of its child sections have a callout) | `check_doc_info__TLDR.md`; then `get_codeblock --outline` to see the summaries |
| "Do the names and paths my docs quote still exist in the code?" (ROUGH) | `check_doc_names <dir|file.md> [--root SRC] [--hq HQ]` (backticked identifiers and paths; `<!-- check_doc_names: ignore ... -->` silences math symbols) | `check_doc_names__TLDR.md`; a finding is a question, not a verdict |

**RULE:** If your task is not in this table, fall back to:
1. Source analysis tools (`find_code_usage`, `get_codeblock`) for facts about code.
2. Card-map tools (`graph_from_cards`, `collect_card_bundle`) for topology and context.
3. Only read raw source files when no tool gives you what you need precisely.

---

## PRE-FLIGHT: Before Using Any Tool

These steps are **mandatory**, not optional:

1. **Open the tool's TLDR before running it:** `__HQ/tools/<name>__TLDR.md`
   - This is your quick-reference for flags, idiomatic usage, and gotchas.
   - Do NOT rely solely on `--help`; TLDR contains patterns specific to this project workflow.
2. **Run from anywhere.** Two roots: `PROJECT_ROOT` (the sources, from `CONFIG__TOOLS.py`) and
   the HQ (`__HQ`, where the tools themselves live). Card tools (`make_interface_card`,
   `validate_cards`, `check_cards_freshness`, `graph_from_cards`, `collect_card_bundle`) take the
   root from the config when `--project-root` is omitted, and the cards from `MAP_DIR` (relative to
   the HQ). Generic tools (`find_code_usage`, `get_codeblock`, `show_pyfile_api`) resolve a relative
   path from `PROJECT_ROOT` first, then cwd (a hit in both -> warning). Explicit flags and absolute
   paths always win. Contract: ProjectStarter `__dev/vision/Vision08__hq-as-anchor.md` (on top of
   `__dev/vision/Vision01__path-and-flag-conventions.md`).
3. **Several source roots** (REQ-025) — our own code AND a foreign core / fork / engine we study,
   in one HQ with one copy of the tools: `PROJECT_ROOTS = {"blender": r"Y:\src\blender"}` (or
   `{"path": ..., "LANGUAGE": "cpp", "STAMP_DIRS": [...]}` — a root's own settings) in
   `CONFIG__TOOLS.py`. Not set -> everything above, unchanged.
   - The default root is `PROJECT_ROOT`, named `main`: its cards stay in `MAP_DIR` with the same ids.
     Another root R: cards in `<MAP_DIR>/R/`; a card names R's file from another root as `R:path`
     (`blender:source/x.cc` — card-format 1.7.0, `CARD_FORMAT.ROOT_REF_SEP`); inside a root paths
     stay bare.
   - **Nothing to remember:** a file picks its root by its path — absolute -> the root holding it;
     `R:path` -> R; relative -> the default root first, then the others (found in several -> a
     warning naming them), then cwd (generic tools). `make_interface_card FILE --cards-dir <HQ>/__map`
     writes a file of R to `<HQ>/__map/R/…`, never into R's own tree.
   - **No flag = all roots** for the map tools: `graph_from_cards` (one graph, ids `R:path`),
     `validate_cards` and `check_cards_freshness` (each root against its own tree and git, orphans
     per root), `collect_card_bundle`. Exception: `make_interface_card --all` / `--stale` = the
     default root only (a foreign tree is huge) — `--project-root @R --all` for another one.
   - `--project-root @R` names one root (its cards folder, its settings); `@` = the default root;
     `replace_in_files @R`. A literal `--project-root <path>` / `--cards-dir` = the old rules.
   - A root may set `LANGUAGE`, `TEST_DIRS`, `BLACKLIST_DIRS`, `DECL_BACKEND`, `CPP_*`, `STAMP_DIRS`,
     `GLSL_*` for itself; unset keys come from the shared config. Contradictions (the default root
     named twice, nested roots, a root name that is a top-level folder of the default root, a
     relative path) stop every tool with `Error: CONFIG__TOOLS: …` — never a silent pick.
     Parsing: `project_roots.py`. Manual check: `test/human_test_commands_multi_root.txt`.

This sequence is: TOOLS.md → `<tool>__TLDR.md` → execute tool. Do not skip step 1.

---

## WORKFLOW PATTERNS — Common Scenarios

### Pattern A: Understanding an unfamiliar file
```
graph_from_cards --file TARGET.py --verbose 1      # see its position + deps + consumers
collect_card_bundle TARGET.py --depth 1            # get card + dependency APIs in one block
find_code_usage --file TARGET.py                   # verify real consumed surface
get_codeblock --file TARGET.py --outline           # structural map before reading code
```

### Pattern B: Assessing blast radius of a change
```
find_code_usage --file CHANGED.py --verbose        # who imports what, at which lines?
graph_from_cards --file CHANGED.py --edges in      # upstream dependents (who breaks?)
# Then for each affected file: get_codeblock --line N --query to see exact usage context
```

### Pattern C: Creating/updating a card
```
make_interface_card FILE.py --cards-dir <HQ>/__map     # write/refresh <HQ>/__map/FILE.py.md (MERGE keeps prose)
# You (the agent) now fill all <|fillN|> placeholders by reading the actual code.
validate_cards                                           # verify format compliance
check_cards_freshness                                    # confirm freshness status
```

### Pattern D: Mass refactoring / migration
```
replace_in_files . "*.py" -r "OLD_TEXT" "NEW_TEXT" --dry-run    # preview impact first!
# Inspect output; if guard needed:
replace_in_files . "*.py" -m 'line.startswith("def ")' "OLD" "NEW" --dry-run
# Once confirmed, rerun WITHOUT --dry-run to apply.
```

---

## PROHIBITIONS — What NOT to Do

- **DO NOT** read entire source files when a tool can give you exactly what you need (card bundle, codeblock, API hint). Use tools first; raw reads are fallback only.
- **DO NOT** run a tool without reading its TLDR file first. You will miss idiomatic flags and project-specific conventions.
- **DO NOT** trust `show_pyfile_api` output as specification — it is an AST hint with possible inaccuracies. Verify against actual code when correctness matters.
- **DO NOT** ignore card freshness. If `check_cards_freshness` marks a card outdated, refresh it before using it for reasoning. Stale cards lead to wrong conclusions.
- **DO NOT** run `replace_in_files` without `--dry-run` first. Always preview the blast radius on text changes across files.

---

## TOOL REFERENCE INDEX

All CLI tools run from project root: `python __HQ/tools/<name>.py [args]`

### Source analysis (facts about raw code)

| Tool | One-liner |
|------|-----------|
| `find_code_usage.py --file PATH` | Reverse import index: who really imports this file/symbol and which symbols they consume |
| `get_codeblock.py --file PATH [--line N]` | Structural block around a line: `--outline` for TOC, `--query` for exact framed text |
| `show_pyfile_api.py FILE.py` | Python AST hint: public functions/classes with signatures + imports (quick glance only) |

### Card map ("second compilation" over `__map/`)

| Tool | One-liner |
|------|-----------|
| `make_interface_card.py FILE [--force]` | Stamp a card skeleton from source (facts auto-filled, prose as `<\|fillN\|>`) |
| `validate_cards.py` | Gate cards against CARD_FORMAT contract; reports issues and awaiting-agent markers |
| `check_cards_freshness.py` | Which cards are stale vs source (git/mtime) + orphans |
| `graph_from_cards.py [--view tree\|depth]` | Project topology from cards: modules, edges, hotspots, cycles, focus slices |
| `collect_card_bundle.py FILE [--depth N]` | Target card + its deps' Public API in one block (for passing context to another agent) |

### Maintenance

| Tool | One-liner |
|------|-----------|
| `replace_in_files.py FOLDER MASK -r FIND WITH [-m EXPR] [-n]` | Batch find-and-replace by mask with optional Python guard; `-n` = dry-run first |

### Non-CLI files (read/edit only, do not run)

| File | One-liner |
|------|-----------|
| `CARD_FORMAT.py` | Card format contract: section names, deps columns, aliases — the schema cards must follow |
| `project_roots.py` | Several named source roots (REQ-025): which root a file belongs to, where its cards live, its own settings — imported by the tools |
| `CONFIG__TOOLS.py` | Per-project defaults: PROJECT_ROOT (sources), PROJECT_ROOTS (optional: more source roots, REQ-025), MAP_DIR + LOG_DIR (relative to the HQ), LANGUAGE, TEST_DIRS, DECL_BACKEND, C/C++: CPP_INCLUDE_DIRS / CPP_STRIP_MACROS / CPP_WRAPPER_MACROS / CPP_PAIRS, GLSL: GLSL_INCLUDE_DIRS / GLSL_HOST, STAMP_DIRS (zone of `--all`) |

Each CLI tool has a one-screen TLDR: `__HQ/tools/<name>__TLDR.md` (glance-and-apply examples).

---

## ENVIRONMENT & DEPENDENCIES

- **Run from anywhere:** `python <HQ>/tools/<name>.py …` — cwd doesn't matter (the agent may start
  outside the project). See "Getting started" above for how `--project-root`, `MAP_DIR` and relative
  paths resolve per tool category (card tools vs generic tools).
- **Language auto-detected from extension.** Python (indentation, stdlib `ast`); `.ts`/`.js`, `.cs`,
  `.cpp`/`.h`/…, `.yaml`/`.yml` (tree-sitter); Markdown (`.md`) and plain text (`.txt`,
  experimental) for `get_codeblock`.
  GLSL shaders (`.glsl .vert .frag .geom .comp .tesc .tese .vs .fs`, Vulkan extensions too) are
  supported by `get_codeblock`; install the supplied wheel separately (the tool prints the command) —
  [wheels/README.md](wheels/README.md).
- **Dependencies are minimal and OPTIONAL per language.** Python, Markdown and plain text work
  with **zero** third-party packages. The tree-sitter languages (incl. YAML) need grammar
  packages — see `get_codeblock/requirements.txt`.
  - `get_codeblock` **preflights**: if a language you use needs a package that isn't installed, it
    prints the exact `pip install` command for the current interpreter (no traceback) — run it and retry.
  - `make_interface_card` on TS/JS & C#: backend `CONFIG__TOOLS.DECL_BACKEND` = `auto` (tree-sitter if
    present, else regex) · `treesitter` (force) · `regex` (force zero-dep fallback). A missing grammar
    prints a one-time stderr WARNING naming the pip package, then falls back to regex.
  - C/C++/CUDA (`make_interface_card`, `find_code_usage`, `graph_from_cards --flags`): needs
    `tree-sitter-cpp` for declarations (no regex fallback); `#include`/`#if` facts are a plain
    directive scan and need nothing. `#if` conditions are TAGGED on edges, never resolved — see
    `make_interface_card__TLDR.md` § C/C++.
  - GLSL shaders (`make_interface_card`, `find_code_usage`): the GLSL grammar wheel from `wheels/`
    (the refusal prints its `pip install`). Cards work in compile units (entry + its includes) and
    count call sites / inlined copies — `make_interface_card__TLDR.md` § GLSL.
  - Install grammars: `<python> -m pip install -r get_codeblock/requirements.txt` (no numpy/torch
    cascade; needs Python >= 3.10). All CLI tools force UTF-8 stdout (cards/commits are often Cyrillic).

---

**END OF DIRECTIVE.** When in doubt about how to use these tools, re-read this file. It is your router; follow it.
