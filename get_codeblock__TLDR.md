# get_codeblock — TLDR

Returns a self-contained structural block containing a line — for code
(`.py` · `.ts .js .mjs .tsx .jsx` · `.cs` · `.cpp .cc .cxx .h .hpp .c .cu .cuh` · `.css .scss`), Markdown
(`.md`: heading sections; YAML frontmatter = one `meta: <keys>` block), YAML (`.yaml .yml`: key/list nesting), plain text (`.txt`:
paragraphs/sections, experimental) and scripts (`.sh .bash` · `.ps1 .psm1` · `.bat .cmd`). Lets an agent get precise context around any location, or a
file's table of contents, without reading the whole file.
GLSL is supported too: `.glsl .vert .frag .geom .comp .tesc .tese .vs .fs` —
functions, structures, interface blocks and global declarations.

> **Paths:** absolute `--file` -> as is. Relative -> first under `--project-root` (not given ->
> `CONFIG__TOOLS.PROJECT_ROOT`), then cwd; found in BOTH (different files) -> the root wins + a
> one-line warning, and the `File:` header shows the full path that was opened. So from anywhere:
> `get_codeblock.py --file src/llama.cpp --outline` — no long paths needed.
>
> **Several roots (REQ-025, `CONFIG__TOOLS.PROJECT_ROOTS`):** no `--project-root` -> an absolute path picks its root, `name:path` names one, a relative path is looked up in the default root, then the others (a hit in several -> warning), then cwd; the root's own `CPP_STRIP_MACROS` / `CPP_WRAPPER_MACROS` apply. `--project-root @name` = that root.

> **Dependencies:** Python (`.py`), Markdown (`.md`), plain text (`.txt`) and batch (`.bat`) are zero-dependency.
> C/C++, C#, TypeScript/JS/TSX, CSS/SCSS, YAML, shell and PowerShell use tree-sitter grammars — see
> `get_codeblock/requirements.txt`. If a needed package is missing, the tool prints the exact
> `pip install` command for the interpreter that ran it (no traceback) — just run it and retry.

> **GLSL dependency:** install the supplied capsule1 wheel separately; see
> [wheels/README.md](wheels/README.md). Ready wheels: CPython >=3.10, Windows x64 and Linux x86_64 (glibc >=2.17).
> Other platforms need a build. The tool prints the absolute wheel command for
> the current Python and refuses the incompatible upstream 1.0.0 binding cleanly.
> Preprocessor branches are retained; recovery around ERROR/MISSING may return
> a larger containing block.

Vulkan GLSL navigation covers `[[unroll]]`/`[[dont_unroll]]` control-flow attributes
and parameterized `coopmat`, `tensorLayoutNV`, `tensorViewNV` types. Queries retain
the original attributes/type arguments; map labels may omit those arguments.
Macro expansion and resolving `#include` are outside this reader; some conditional
preprocessor regions still require a broader containing block.

## Route yourself

| Your goal | Command |
| --- | --- |
| "What's in this file? Where do I go?" | `--file PATH` (bare — defaults to `--outline`) |
| "Pull the exact text of the section/function at `--line N` " | `--file PATH --line N --query` |
| "I know the NAME (function/type/macro/prototype), not the line" | `--file PATH --name NAME` (exact → its text; else candidates) |
| "I know the name only roughly / a whole family" | `--file PATH --name "sched new"` · `--name "ggml_rope_*"` |
| "Give me the parent/grandparent block, not the innermost `--line N` " | add `--ancestor-level 1`, `2`, ... |
| "Give me block N counting from the file top for given `--line N` " | add `--level 1`, `2`, ... |
| "Big file — cap outline to top 2 levels" | `--file PATH --level 2 --outline` |
| "Grep gave me N hits — where do they all live, one call" | `--file PATH --line a,b,c` (batch, one merged map) |
| "Pull N blocks by line, one call" | `--file PATH --line a,b,c --query` (merges touching/nested ranges) |
| "Table of contents of exactly the object I landed on `--line N` " | `--file PATH --line N --outline` (a top-level hit → that object's own map, even in a monster file) |
| "Table of contents of its immediate (named) parent, one level up" | `--file PATH --line N --ancestor-level 1 --outline` |

## `--name` — a name instead of a line

`--name` is not a mode: it finds the declared name in the file and hands its line(s) to the usual
`--line` render. Only the FIRST output line is new — it says what was found:

```
//name: "ggml_backend_sched_new" — exact, line 319          -> then the --line 319 --query text
//name: "GGML_BACKEND_API" — ambiguous: 4 exact; …          -> then --line 9,10,13,16 --outline
//name: "sched new" — no exact; closest 1 (words); …        -> then --line 319 --outline (never a block)
//name: "zzz" — nothing similar; try --outline              -> exit 2
```
- Names come from the same tree as `--outline`: functions, classes, methods, C/C++ prototypes,
  `#define`, `typedef`, enum members, struct fields, module constants, Markdown headings. Not
  imports, not function locals.
- Qualify with `::` or `.` (`Api.beta`, `ns::Foo::bar`); template args and spaces are ignored;
  quote anything with `< > & * |` for the shell. `*`/`?` list a family (top 10 + a count).
- Not exact -> ranked candidates: case-insensitive > substring > all words > typo.

## C/C++ macros

Macros tree-sitter cannot know are cut before parsing, keeping every line and column
(`get_codeblock/cpp_source.py`): wrappers (`GGML_DEPRECATED(decl, "hint")` -> `decl`), export/
attribute macros (`GGML_API`, `GGML_ATTRIBUTE_FORMAT(1, 2)`), CUDA qualifiers. Which ones: the
file's own `#define`s (a macro whose every definition is `func`+attributes or attributes only)
plus `CPP_STRIP_MACROS` / `CPP_WRAPPER_MACROS` of the HQ config for macros defined elsewhere.
`--query` always prints the ORIGINAL text; only outline labels show the cleaned head.

## Workflow

```
get_codeblock --file PATH                   # outline: find the line you want
get_codeblock --file PATH --line N --query  # pull that exact block, byte-for-byte
```

## Batch — `--line` takes an array

`--line 1827,606,867` — one file parse, not N calls. `--level`/`--ancestor-level` take an array
too, broadcast against `--line` (one value → replicated; shorter → last value repeats; longer →
excess ignored). Same three modes as single-line, just merged:
- bare → survey: one merged map of the whole batch (shared ancestors print once, not per hit).
- `--outline` → one merged tree (same merge, sourced from the outline itself).
- `--query` → one `■BLOCK` per resolved range; ranges that touch or nest COLLAPSE into one —
  returning the same file text twice, or with a fake seam where the source has none, isn't a
  format quirk, it's wrong output.

## Level addressing — two flags, one for each direction

- The **level printed in the ladder/outline** (the bare number in front of each row) = real nesting
  depth (1 = file top, deeper = higher number). `--query`'s own `■BLOCK : A-B` never states a level
  at all — it's the exact printed range, true by construction; if a query merged >1 resolved block
  it adds a same-line ` = ranges : Level L  A-B, Level L  A-B, …` tail listing each real constituent
  instead of one (possibly wrong) number for the whole span.
- Picking a block at `--line N` — two self-describing flags (don't mix):
  - **`--ancestor-level N`** = relative — walk N blocks **up** from where the line lands
    (`0` = the innermost block itself, the default; `1` = parent; `2` = grandparent). This is
    the usual one. (Internally = `--level -N`; the raw negative form still works.)
  - **`--level N`** = absolute — jump to depth N counted from the file **top** (`1` = top).
  - With `--outline`, `--level N` instead caps the max depth shown — it's not an address there.

## Gotchas

- **Bare `--outline` is an adaptive OVERVIEW, not the full tree.** It sizes depth to
  the file: tiny files / a lone top-level object expand to level 2; otherwise it shows
  level 1 only when a deeper map would exceed ~15% of the file or ~40 rows. The header
  line reports total depth + per-level counts (`max depth 3, L1=1 L2=5 L3=1, showing
  levels 1..2`) so you know there's more. Add `--level N` for an EXACT depth cap (high
  N = everything).
- **`--query` auto-escalates a too-small result.** A resolved block under ~12 non-blank
  lines (a lone top-level `import` band, a single orphan statement, …) gets neighboring
  blocks pulled in until it's actually informative (capped ~40 lines) — a `#parameters
  escalated: --line A -> --line A,B,C …` line says exactly what changed. Add `--force`
  to get the literal requested range instead, no escalation.
- **A large, flat TSX/JSX block gets a heads-up, not a fix.** A big `return (...)` full
  of JSX isn't broken into landmarks yet (known gap) — `--outline`/`--query` on one
  print a `known limitation: …` note instead of silently handing you an unstructured
  wall; fall back to `Read` for that block's exact content.
- Transparent frames (a C#/C++ `namespace`, `extern "C"`) render with a `.` marker
  instead of a level number — they're a wrapper, not a nesting level.
- `--outline` works for Python (indentation), Markdown (headings), plain text (blank-line
  paragraphs/sections, experimental), YAML (key/list nesting), and the tree-sitter languages
  C/C++, C#, TypeScript/JS/TSX (`.ts .js .tsx .jsx`), and CSS/SCSS (`.css .scss`). SCSS note:
  `@mixin`/`@include`/`@function` WITH parameters parse imperfectly (css grammar), but nested
  rule sets, `&` nesting and `@media`/`@supports` are solid; a TOP-LEVEL `$var: value;` used to
  blow up the whole file's parse and is now masked into a comment before parsing.
- **Markdown section note.** A typed callout (`> [!info] …`) in a section's own body (up to its
  first child heading; fenced code skipped) shows after the heading in `--outline` (and `--dot`,
  outline batch), set off by two spaces like a code block's comment:
  `### kLawCapture  [info] The capture law: …` — whole callout joined into one line, cut at 200
  chars. Several → by type: `summary`, `info`, `note`, any other, `warning` last; first of the best
  type wins. A plain `> quote` shows nothing. `--query` and block ranges are unchanged: the callout stays in the section body.
- **A `--line` that resolves to nothing is `Missing`, not an error.** Every mode prints what did
  resolve plus a commented `Missing: line N — out of range (1-M)` / `— no block found`, and exits 0;
  exit 1 only when NONE of the requested lines resolved (`--name` with nothing similar: exit 2).
- **A line ends at `\n`** — the numbering grep and tree-sitter use; `U+2028`, `\f`, a lone `\r`
  stay inside their line. The importable API (`get_codeblock(..., query=True)["text"]`,
  `views.Source.lines`) keeps the file's own endings (CRLF stays CRLF); the printed picture is
  `\n`-only.
- **Not UTF-8?** Read anyway: cp1251 when the text has Russian words, else cp1252, last resort
  latin-1 (never fails, rows stay). The header says so: `File: … · not UTF-8, read as cp1251`.
  Reading only — a tool that WRITES the file (split_monster, replace_in_files) still wants UTF-8.
- Outline **numbers named blocks** (functions/classes/methods/rules). In JS/TS that includes
  name-bound arrows/functions (`const Foo = () => {…}`, `value: () => {…}`, class fields) — React
  components show up; expression-bodied arrows and anonymous inline callbacks stay out by design.
  At the **file level** it ALSO shows filler bands — imports, module constants, comment/license
  blocks — as `.` rows with an **index label** (`imports: os, sys, …`, `assign: logger`): the
  file's data-at-a-glance, not noise. Inside blocks, only named ones show.
- **Depth is one truth (one engine)**: `--line`'s ladder, `--outline`, and `line_level` (the depth
  a tool reports for a symbol) all agree — same block boundaries for the same line, by construction.
  A multi-line `{…}` (incl. JS object literals / arrow bodies) is a block; a one-line
  `if (x) return;` / single-line `{…}` is not.
- **A block ends at its last content line** (like `}`); trailing blank/comment lines belong to the
  next block's preamble. `--outline` ranges are exact for the tree-sitter languages — including
  Python with its grammar installed. Markdown headings are a TOC estimate (line before the next
  same-or-shallower heading); Python's `ast`-fallback (no grammar) is reduced — use `--query` for
  the precise boundary in those.
- **Piped/programmatic output is clean**: every metadata line is comment-prefixed and parseable;
  only the green human hints (legend, "add --level N") are suppressed off a real terminal
  (`isatty()`).
- `--query` prints `#File: PATH (N lines)` once, at the very top, before any `■BLOCK` — so the
  whole call self-identifies its source even with several blocks in one output.
- **`■` = "this line is ours, not the file's"** — `■BLOCK`/`■END` never occur at the start of a
  real source line, so a human pasting a chunk of terminal output straight into code can't
  mistake one for a real comment. Everything else printed (metadata, TTY hints) is still just the
  language's own comment syntax, no marker.

## Not Enough info? whats next? - read `get_codeblock__GUIDE.md`
