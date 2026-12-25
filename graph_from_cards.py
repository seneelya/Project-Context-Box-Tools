#!/usr/bin/env python3
"""Плоская топология проекта из карточек __map/ («вторая компиляция»).

Из каждой карточки достаёт: id (root-relative путь исходника = путь карточки без
`.md`), однострочную сводку (из H1 `# name<ext> — summary`) и depends_on (колонка
"From file" таблицы "Internal dependencies"). Выдаёт СКУПОЙ плоский текст: модули
со сводками и зависимостями + производные срезы (точки входа, листья). Агент
грузит это один раз и дальше рассуждает сам — impact/chain/layers в уме.

Колонка "From file" детектится по имени заголовка (англ. "From file" или
рус. "Из файла"), так что тул работает и на старых карточках. Ссылки, которые не
удалось сопоставить карточке, честно выводятся в конце (сигнал к нормализации).

Виды карты (--view): tree (по дереву каталогов, ДЕФОЛТ) | depth (0=листья→точки входа).
Ось --edges: out (только '→') | in (только '←') | inout (обе стороны, ДЕФОЛТ).
Плотность --verbose: 0 (только модули+связи) | 1 (с описаниями, ДЕФОЛТ).
Фокус: --file PATH [--hops N]; health: --cycles; coverage: --discrepancies.

Использование:
    python graph_from_cards.py [--project-root PATH] [--view tree|depth]
                               [--edges out|in|inout] [--verbose 0|1]
    python graph_from_cards.py [--file <path> [--hops N]]     # фокус-срез (радиус только с --file)
    python graph_from_cards.py --cycles                       # циклы A → B → C → A
    python graph_from_cards.py --discrepancies [--group-by kind|package|card]
                                                              # свод «карта vs реальность»
Карточки: --cards-dir > CONFIG__TOOLS.MAP_DIR (от __HQ) > <project-root>/__map/
(корень: флаг > CONFIG__TOOLS.PROJECT_ROOT; явный --project-root -> всегда <root>/__map).
"""

import argparse
import os
import json
import re
import sys
from collections import namedtuple
from pathlib import Path

import CARD_FORMAT as cf

try:
    import termstyle
except ImportError:                         # утилиты нет -> работаем без краски, не падаем
    class termstyle:                        # noqa: N801 (shim под именем модуля)
        @staticmethod
        def md(text):
            return text

_DASH = re.compile(r"\s+[—–-]\s+")   # legacy "# name — summary" separator


def resolve_project_root(cli_value):
    """Корень проекта для card-тулов (`__map/` не существует «относительно cwd»).
    Общий резолвер для тесно связанного семейства `graph_from_cards`/`validate_cards`/
    `check_cards_freshness` (не для всего пакета — generic-тулы резолвят иначе, см.
    __dev/vision/Vision01__path-and-flag-conventions.md).

    - не задан -> неявно `CONFIG__TOOLS.PROJECT_ROOT` СВОЕГО штаба (Vision08): штаб может лежать
      вне исходников, поэтому «корень обязан быть предком тула» больше не требуется. Проверки:
      конфига/значения нет -> отказ (не тихий cwd: агент может стоять где угодно, напр. в `SRC/`);
      папки нет -> отказ; значение ОТНОСИТЕЛЬНОЕ (легаси `or "."`) -> резолвится от cwd, т.е.
      зависит от того, где стоишь, -> для него старая проверка «корень — предок тула» остаётся;
    - `"@"` -> то же значение, явно, БЕЗ проверок — пользователь осознанно так решил;
    - литеральный путь -> буквально, без проверки.
    """
    named = _named_root(cli_value)
    if named is not None:
        return named.path
    if cli_value is not None and str(cli_value) != "@":
        return Path(cli_value).resolve()

    cfg_root = getattr(own_config(), "PROJECT_ROOT", None) or None
    if cfg_root is None and own_roots().default is not None:     # REQ-025: only PROJECT_ROOTS["main"]
        cfg_root = str(own_roots().default.path)

    if str(cli_value) == "@":
        if cfg_root is None:
            sys.stderr.write("Error: --project-root @ requires CONFIG__TOOLS.PROJECT_ROOT, "
                              "but it isn't set.\n")
            sys.exit(2)
        return Path(cfg_root).resolve()

    # cli_value is None: неявный путь — с проверкой на вменяемость.
    if cfg_root is None:
        sys.stderr.write(
            f"Error: no CONFIG__TOOLS.PROJECT_ROOT in {hq_root() / 'tools'} — pass --project-root "
            f"explicitly.\n")
        sys.exit(2)
    root_abs = Path(cfg_root).resolve()
    if not root_abs.is_dir():
        sys.stderr.write(f"Error: CONFIG__TOOLS.PROJECT_ROOT ({root_abs}) is not a directory — "
                          f"pass --project-root explicitly.\n")
        sys.exit(2)
    here = Path(__file__).resolve().parent
    if not Path(cfg_root).is_absolute() and not (here == root_abs or root_abs in here.parents):
        sys.stderr.write(
            f"Error: CONFIG__TOOLS.PROJECT_ROOT is relative ({cfg_root!r} -> {root_abs}, from cwd) "
            f"and doesn't contain this tool ({here}) — set it to an absolute path, or pass "
            f"--project-root explicitly (a path, or @ to force this value anyway).\n")
        sys.exit(2)
    return root_abs


def own_roots():
    """Named source roots of this HQ's config (REQ-025, `project_roots.py`). One root without
    `PROJECT_ROOTS`; a contradiction in the config -> error + exit 2."""
    import project_roots
    return project_roots.load(own_config()) if own_config() is not None else project_roots.Roots([])


def _named_root(cli_value):
    """`--project-root @name` -> that configured root (REQ-025); anything else -> None.
    `@` alone stays the default root, as before. An unknown name -> error + exit 2."""
    v = None if cli_value is None else str(cli_value)
    if not v or not v.startswith("@") or v == "@":
        return None
    roots = own_roots()
    r = roots.by_name(v[1:])
    if r is None:
        sys.stderr.write(f"Error: --project-root {v}: no root '{v[1:]}' in CONFIG__TOOLS "
                         f"(known: {', '.join(roots.names()) or 'none'}).\n")
        sys.exit(2)
    return r


def multi_roots(project_root_arg, cards_dir_arg=None):
    """Roots to walk ALL of (REQ-025), or None for the old single-root run. All roots only when
    the config has several and the call names none: no `--project-root`, and `--cards-dir` absent
    or the configured map itself (`<HQ>/__map`, the documented spelling)."""
    if project_root_arg is not None:
        return None
    roots = own_roots()
    if not roots.multi:
        return None
    if cards_dir_arg and Path(cards_dir_arg).resolve() != roots.default.cards_dir.resolve():
        return None
    return roots


def other_roots_cards(project_root, cards_dir):
    """REQ-025: card folders of OTHER roots inside this root's cards dir (`<MAP_DIR>/<name>/`) —
    a single-root walk (`--project-root @`, `@name`) leaves them out. Empty for a one-root config
    or a cards dir that isn't the root's own: there everything under it is walked, as before."""
    roots = own_roots()
    if not roots.multi or project_root is None:
        return []
    r = roots.exact(project_root)
    if r is None or Path(cards_dir).resolve() != r.cards_dir.resolve():
        return []
    return [s.resolve() for s in roots.skip_dirs(r)]


def card_files(cards_dir, skip=()):
    """`*.md` under cards_dir, sorted, minus the `skip` folders (other_roots_cards)."""
    return sorted(p for p in Path(cards_dir).rglob("*.md")
                  if not skip or not any(s in p.resolve().parents for s in skip))


def hq_root():
    """Штаб (`__HQ`) — родитель папки, где лежит сам тул (`<HQ>/tools/<tool>.py`). Вычисляется,
    не конфигурируется: не зависит ни от cwd, ни от PROJECT_ROOT (Vision08 §2)."""
    return Path(__file__).resolve().parent.parent


def own_config():
    """Конфиг СВОЕГО штаба (`<HQ>/tools/CONFIG__TOOLS.py`), или None. Через обычный import:
    для запущенного скрипта sys.path[0] = папка тула, так что это и есть соседний файл."""
    try:
        import CONFIG__TOOLS
        return CONFIG__TOOLS
    except Exception:
        return None


def hq_path(value):
    """Путь из конфига, заданный относительно штаба (MAP_DIR, LOG_DIR при схеме >= 2)."""
    p = Path(value)
    return p if p.is_absolute() else (hq_root() / p).resolve()


def resolve_cards_dir(cards_dir_arg, project_root_arg, project_root):
    """Каталог карточек (Vision08 §3 п.2) — единая точка для всех card-тулов:
    1. `--cards-dir X` -> X;
    2. `--project-root <путь>` задан явно -> `<root>/__map` (MAP_DIR конфига НЕ применяется: ID
       карточек относительны корню, чужой проект в нашей карте = каша);
    3. иначе (корень из конфига, в т.ч. `@`) -> `CONFIG__TOOLS.MAP_DIR` от штаба; ключа нет ->
       легаси `PROJECT_ROOT/__map`."""
    named = _named_root(project_root_arg)
    if named is not None:
        # REQ-025: `@name` -> that root's own folder in the map; `--cards-dir <the map>` too
        # (the map holds every root, `<MAP_DIR>/<name>/`), any other --cards-dir is literal.
        if cards_dir_arg and Path(cards_dir_arg).resolve() != own_roots().default.cards_dir.resolve():
            return Path(cards_dir_arg).resolve()
        return named.cards_dir
    if cards_dir_arg:
        return Path(cards_dir_arg).resolve()
    if project_root_arg is not None and str(project_root_arg) != "@":
        return Path(project_root) / "__map"
    map_dir = getattr(own_config(), "MAP_DIR", None)
    return hq_path(map_dir) if map_dir else Path(project_root) / "__map"


def load_config_at(root):
    """Load `<root>/__HQ/tools/CONFIG__TOOLS.py` directly by file path (REQ-007) — a card-tool
    that already resolved a target `--project-root` R must read R's own settings (TEST_DIRS,
    LANGUAGE, DECL_BACKEND...), not whatever `CONFIG__TOOLS.py` happens to sit next to the
    running script via `import CONFIG__TOOLS`/sys.path (a bulk `--all` run from a dev checkout
    against a foreign project silently used the dev checkout's own TEST_DIRS otherwise).
    Returns the loaded module, or None if `R` has no such file / it fails to import.

    Vision08: if R IS our own PROJECT_ROOT, the settings are our own HQ's config — the HQ may live
    outside R, so `R/__HQ/tools/` would miss it. `R/__HQ/tools/` stays the lookup for a FOREIGN R."""
    import importlib.util

    own = own_config()
    try:
        roots = own_roots()
        r = roots.exact(root)
    except SystemExit:
        raise
    except Exception:
        r = None
    if r is not None:                      # REQ-025: a configured root -> its settings over ours
        return roots.settings(r, own)
    own_root = getattr(own, "PROJECT_ROOT", None)
    if own_root:
        try:
            if Path(own_root).resolve() == Path(root).resolve():
                return own
        except OSError:
            pass
    path = Path(root) / "__HQ" / "tools" / "CONFIG__TOOLS.py"
    if not path.is_file():
        return None
    try:
        spec = importlib.util.spec_from_file_location("_target_config_tools", path)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        return mod
    except Exception:
        return None


_CELL_SPLIT = re.compile(r"(?<!\\)\|")


def fold_by_folder(files, top=6):
    """'ggml/src/ggml-cuda 135, src 4, +3 in 2 more folder(s)'. Adaptive depth: the DEEPEST
    folder level whose `top` folders still cover at least half of the files — a concentrated set
    keeps precise folders, a spread one climbs until the grouping says something."""
    from collections import defaultdict
    dirs = [f.rsplit("/", 1)[0] if "/" in f else "." for f in (x.replace("\\", "/") for x in files)]
    if not dirs:
        return ""
    depth = max(d.count("/") + 1 for d in dirs)
    while True:
        by_dir = defaultdict(int)
        for d in dirs:
            by_dir["/".join(d.split("/")[:depth])] += 1
        shown = sum(sorted(by_dir.values(), reverse=True)[:top])
        if shown * 2 >= len(files) or depth <= 1:
            break
        depth -= 1
    ranked = sorted(by_dir.items(), key=lambda kv: (-kv[1], kv[0]))
    parts = [f"{d} {n}" for d, n in ranked[:top]]
    rest = ranked[top:]
    if rest:
        parts.append(f"+{sum(n for _d, n in rest)} in {len(rest)} more folder(s)")
    return ", ".join(parts)


def split_cells(row):
    """'| a | b \\| c |' -> ['a', 'b | c'] — делит по НЕэкранированной `|` (GitHub-markdown:
    `\\|` внутри ячейки — буквальная черта; нужно C++-условиям `A || B` в колонке Kind)."""
    body = row.strip()
    if body.startswith("|"):
        body = body[1:]
    if body.endswith("|") and not body.endswith("\\|"):
        body = body[:-1]
    return [c.replace("\\|", "|") for c in _CELL_SPLIT.split(body)]


def escape_cell(text):
    """Обратное к split_cells: `|` в тексте ячейки -> `\\|`."""
    return text.replace("|", "\\|")


def _cells(row):
    """'| a | b | c |' -> ['a','b','c'] (снятые бэктики/пробелы)."""
    return [c.strip().strip("`").strip() for c in split_cells(row)]


def _is_sep(cells):
    return bool(cells) and all(c and set(c) <= set("-: ") for c in cells)


def _row_cell(cells, cols, name):
    i = cols.get(name)
    return cells[i].strip() if i is not None and i < len(cells) else ""


def parse_card(path, cards_dir):
    """-> {'id', 'summary', 'deps_raw': [<File Path строки>], 'seams_raw': [{Target/Symbol/
    Kind/Shape/Why}, ...]}. Держит и новую форму (сводка на 2-й строке), и легаси
    (`# name — summary`). Runtime seams (Plan03/Vision07) — ОТДЕЛЬНАЯ таблица, читается тем же
    построчным проходом, но в свой собственный список: связи оттуда не смешиваются с import-
    рёбрами (deps_raw), а резолвятся отдельно в build_graph()."""
    node_id = path.relative_to(cards_dir).as_posix()[:-3]  # без '.md'
    summary = ""
    name_seen = False
    deps_raw = []
    deps_kind = []            # Kind cell per deps_raw row (C/C++: conditional(<#if>), Plan08)
    pairs_raw = []            # `pair:` line of ## Build facts (C/C++ header <-> implementation)
    seams_raw = []
    in_deps = in_seams = in_facts = False
    col_idx = 1
    kind_idx = None
    header_seen = seam_header_seen = False
    seam_cols = {}

    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not name_seen and s.startswith("# ") and not s.startswith("## "):
            name_seen = True
            head = s[2:].strip()
            if _DASH.search(head):                       # легаси: "# name — summary"
                summary = _DASH.split(head, 1)[1].strip()
            continue
        if (name_seen and not summary and s and not s.startswith("#")
                and cf.for_importers_text(s) is None):         # Plan14 field is not the summary
            summary = s                                  # новая форма: сводка на след. строке
        if s.startswith("## "):
            title = cf.canon(s[3:].strip())
            in_deps = title == "In-Project Dependencies"
            in_seams = title == cf.RUNTIME_SEAMS_SECTION
            in_facts = title == cf.BUILD_FACTS_SECTION
            header_seen = False
            seam_header_seen = False
            continue
        if in_deps and s.startswith("|"):
            cells = _cells(line)
            if _is_sep(cells):
                continue
            if not header_seen:                          # строка заголовка таблицы
                header_seen = True
                for i, c in enumerate(cells):
                    if cf.canon(c) == cf.EDGE_COLUMN:
                        col_idx = i
                    elif cf.canon(c) == "Kind":
                        kind_idx = i
                continue
            if col_idx < len(cells):
                val = cells[col_idx]
                if val and not cf.is_empty(val):
                    deps_raw.append(val)
                    deps_kind.append(cells[kind_idx] if kind_idx is not None and kind_idx < len(cells) else "")
        if in_facts and s.startswith("pair:"):
            pairs_raw.extend(re.findall(r"`([^`]+)`", s))
        if in_seams and s.startswith("|"):
            cells = _cells(line)
            if _is_sep(cells):
                continue
            if not seam_header_seen:                     # строка заголовка таблицы
                seam_header_seen = True
                seam_cols = {cf.canon(c): i for i, c in enumerate(cells)}
                continue
            target = _row_cell(cells, seam_cols, "Target")
            if target and not cf.is_empty(target):
                seams_raw.append({
                    "target": target,
                    "symbol": _row_cell(cells, seam_cols, "Symbol"),
                    "kind": _row_cell(cells, seam_cols, "Kind"),
                    "shape": _row_cell(cells, seam_cols, "Shape"),
                    "why": _row_cell(cells, seam_cols, "Why"),
                })
    return {"id": node_id, "summary": summary, "deps_raw": deps_raw, "deps_kind": deps_kind,
            "pairs_raw": pairs_raw, "seams_raw": seams_raw}


# --- build conditions (C/C++ `#if` on an include edge, Plan08) -------------------------------

_COND_KIND = re.compile(r"^conditional\((.*)\)$")
_COND_TOKEN = re.compile(r"\s*(defined|[A-Za-z_]\w*|\d+[\w]*|&&|\|\||==|!=|>=|<=|[!()<>+\-*/%?:,&|^~])")


def edge_condition(kind_cell):
    """Kind cell -> the #if expression (None = unconditional)."""
    m = _COND_KIND.match((kind_cell or "").strip())
    return m.group(1).strip() if m else None


class _CondEval:
    """Three-valued (True / False / None=unknown) evaluation of a #if expression for a set of
    build flags. Kleene logic: `A && unknown` is False only if A is False, etc. Anything the
    evaluator does not model (arithmetic, comparisons, __has_include) -> unknown, never a guess."""

    def __init__(self, on, off, families):
        self.on, self.off, self.families = on, off, families

    def value(self, name):
        if name in self.on:
            return True
        if name in self.off or any(name.startswith(f) for f in self.families):
            return False
        return None

    def run(self, expr):
        toks, pos = [], 0
        while pos < len(expr):
            m = _COND_TOKEN.match(expr, pos)
            if not m:
                return None
            toks.append(m.group(1))
            pos = m.end()
            while pos < len(expr) and expr[pos].isspace():
                pos += 1
        self.toks, self.i = toks, 0
        try:
            v = self._or()
        except (IndexError, ValueError):
            return None
        return v if self.i == len(self.toks) else None

    def _peek(self):
        return self.toks[self.i] if self.i < len(self.toks) else None

    def _or(self):
        v = self._and()
        while self._peek() == "||":
            self.i += 1
            w = self._and()
            v = True if (v is True or w is True) else (False if (v is False and w is False) else None)
        return v

    def _and(self):
        v = self._unary()
        while self._peek() == "&&":
            self.i += 1
            w = self._unary()
            v = False if (v is False or w is False) else (True if (v is True and w is True) else None)
        return v

    def _unary(self):
        t = self._peek()
        if t == "!":
            self.i += 1
            v = self._unary()
            return None if v is None else (not v)
        return self._primary()

    def _primary(self):
        t = self._peek()
        if t is None:
            raise ValueError("eof")
        self.i += 1
        if t == "(":
            v = self._or()
            if self._peek() != ")":
                raise ValueError(")")
            self.i += 1
            return self._maybe_cmp(v)
        if t == "defined":
            if self._peek() == "(":
                self.i += 1
                name = self.toks[self.i]
                self.i += 2
            else:
                name = self.toks[self.i]
                self.i += 1
            return self.value(name)
        if t[0].isdigit():
            try:
                return self._maybe_cmp(int(t.rstrip("uUlL"), 0) != 0)
            except ValueError:
                return self._maybe_cmp(None)
        if t[0].isalpha() or t[0] == "_":
            if self._peek() == "(":           # function-like: __has_include(...), FOO(x)
                depth = 0
                while self._peek() is not None:
                    tk = self.toks[self.i]
                    self.i += 1
                    depth += tk == "("
                    depth -= tk == ")"
                    if depth == 0:
                        break
                return self._maybe_cmp(None)
            return self._maybe_cmp(self.value(t))
        raise ValueError(t)

    def _maybe_cmp(self, v):
        """Comparison / arithmetic after an operand -> unknown (the evaluator does not do math)."""
        if self._peek() in ("==", "!=", ">=", "<=", ">", "<", "+", "-", "*", "/", "%", "&", "|", "^", "?"):
            while self._peek() not in (None, "&&", "||", ")"):
                self.i += 1
            return None
        return v


def flag_evaluator(flags):
    """`--flags GGML_USE_CUDA,GGML_USE_VULKAN,!GGML_USE_METAL` -> _CondEval. A flag turned ON also
    switches OFF the rest of its FAMILY (same prefix up to the last `_`: GGML_USE_*) — that is what
    "build with CUDA+Vulkan" means; names outside any family stay unknown (_WIN32, NDEBUG ...)."""
    on, off, fams = set(), set(), set()
    for f in flags:
        f = f.strip()
        if not f:
            continue
        if f.startswith("!"):
            off.add(f[1:])
        else:
            on.add(f)
            if "_" in f.strip("_"):
                fams.add(f[:f.rstrip("_").rfind("_") + 1])
    return _CondEval(on, off, fams)


def _resolve_tok(raw, ids, by_base):
    """Токен зависимости/seam-цели -> id карточки, ТОЧНО как раньше резолвились File Path
    (Plan02): отбросить хвост (' (lazy)' и пр.), точное совпадение, иначе уникальный базовый
    путь. None, если не резолвится (неоднозначно или нет такой карточки) — не ошибка сама по
    себе, вызывающий код решает, что это значит (unresolved-dep vs free-text seam target)."""
    tok = raw.split()[0] if raw.split() else raw
    tok = tok.strip().lstrip("./")
    if tok in ids:
        return tok
    cand = by_base.get(tok.split("/")[-1], [])
    return cand[0] if len(cand) == 1 else None


def _parse_roots(roots):
    """REQ-025: cards of every root. id = '<name>:<path>' outside the default root (bare inside
    it, as before); the default root's walk leaves the other roots' folders (`<MAP_DIR>/<name>/`)
    out. -> (parsed {id: card}, root of each id {id: Root}, per-root id sets, per-root by_base)."""
    parsed, root_of, ids_r, base_r = {}, {}, {}, {}
    for r in roots.all:
        ids_r[r.name], base_r[r.name] = set(), {}
        for p in roots.iter_cards(r):
            if "." not in p.stem:
                continue
            c = parse_card(p, r.cards_dir)
            rel = c["id"]
            c["id"] = r.prefix + rel
            parsed[c["id"]] = c
            root_of[c["id"]] = r
            ids_r[r.name].add(rel)
            base_r[r.name].setdefault(rel.split("/")[-1], []).append(rel)
    return parsed, root_of, ids_r, base_r


def build_graph(cards_dir, flags=None, roots=None, skip=()):
    """-> {'nodes': {id: {summary, deps:[id], seams:[{target,target_id,symbol,kind,shape,why}]}},
    'indeg': {id:int}, 'unresolved': [(id, raw)]}.

    `seams` (Plan03/Vision07) — Runtime seams, зарезолвленные ОТДЕЛЬНО от deps: `target_id` —
    id карточки-цели, если Target похож на путь проекта и резолвится; None, если это свободный
    текст вне проекта (внешний бинарник/шина/URL — не ошибка, просто без ребра, см. Vision07).

    `roots` (REQ-025, `project_roots.Roots` with several roots) -> one graph over every root:
    ids of a non-default root are `name:path`, a bare reference resolves inside the card's own
    root, `name:path` inside the named one. None -> `cards_dir` alone, exactly as before
    (`skip`: other roots' folders inside it, see other_roots_cards)."""
    if roots is not None and roots.multi:
        parsed, root_of, ids_r, base_r = _parse_roots(roots)

        def resolve(raw, nid):
            parts = raw.split()
            tok = parts[0] if parts else raw
            r, rest = roots.resolve_ref(tok.strip(), root_of[nid])
            hit = _resolve_tok(rest, ids_r[r.name], base_r[r.name])
            return r.prefix + hit if hit else None

        def ref_split(raw, nid):
            parts = raw.split()
            tok = parts[0] if parts else raw
            r, rest = roots.resolve_ref(tok.strip(), root_of[nid])
            return r.prefix, rest
    else:
        # карточка = '<name>.<ext>.md' (в stem есть точка); отсекает отчёты вроде _cards_summary_report.md
        cards = [p for p in (card_files(cards_dir, skip) if skip else cards_dir.rglob("*.md")) if "." in p.stem]
        parsed = {}
        for p in cards:
            c = parse_card(p, cards_dir)
            parsed[c["id"]] = c

        ids = set(parsed)
        by_base = {}
        for i in ids:
            by_base.setdefault(i.split("/")[-1], []).append(i)

        def resolve(raw, nid):
            return _resolve_tok(raw, ids, by_base)

        def ref_split(raw, nid):
            return "", raw

    ev = flag_evaluator(flags) if flags else None
    flag_info = {"flags": list(flags or []), "dropped": [], "unknown": []}
    nodes = {}
    unresolved = []
    # REQ-027: what this card-only pass could not place, with what `resolve_pending` needs to
    # place it later on nodes without cards: ("dep", nid, raw, kind) / ("pair", nid, raw, None) /
    # ("seam", nid, raw, seam index)
    pending = []
    for nid, c in parsed.items():
        deps = set()
        conds = {}                               # dep -> #if expression; absent = unconditional
        plain = set()
        for raw, kind in zip(c["deps_raw"], c.get("deps_kind") or [""] * len(c["deps_raw"])):
            resolved = resolve(raw, nid)
            if not resolved:
                unresolved.append((nid, raw))
                pending.append(("dep", nid, raw, kind))
                continue
            cond = edge_condition(kind)
            if cond is None:
                plain.add(resolved)
            else:
                conds[resolved] = f"{conds[resolved]} || {cond}" if resolved in conds else cond
            deps.add(resolved)
        for d in plain:
            conds.pop(d, None)
        _apply_flags(nid, deps, conds, ev, flag_info)
        deps.discard(nid)
        conds.pop(nid, None)
        pair = []
        for r in c.get("pairs_raw", []):
            p = resolve(r, nid)
            if p is None:
                pending.append(("pair", nid, r, None))
            elif p != nid:
                pair.append(p)

        seams = []
        for row in c["seams_raw"]:
            target_id = resolve(row["target"], nid)
            if target_id is None:
                pending.append(("seam", nid, row["target"], len(seams)))
            elif target_id == nid:
                target_id = None   # self-reference — не ребро, как и в deps (deps.discard(nid))
            seams.append({**row, "target_id": target_id})
        nodes[nid] = {"summary": c["summary"], "deps": sorted(deps), "seams": seams,
                      "dep_conds": conds, "pair": pair}

    indeg = {i: 0 for i in nodes}
    for n in nodes.values():
        for d in n["deps"]:
            if d in indeg:
                indeg[d] += 1
    return {"nodes": nodes, "indeg": indeg, "unresolved": unresolved, "flag_info": flag_info,
            "pending": pending, "ref_split": ref_split,
            "prefixes": [r.prefix for r in roots.all] if roots is not None and roots.multi else [""]}


def resolve_pending(graph, flags=None):
    """REQ-027: after `add_source_nodes`, place the card references the card-only pass left
    unresolved (deps, pairs, seam targets) on ALL graph nodes — files without cards included.
    Only what was unresolved is looked at: an edge the card pass resolved never changes.
    Same rule as there (`_resolve_tok`): exact path, else a unique basename, inside the
    reference's root (bare -> the card's own root, `name:path` -> that root). The card stays the
    truth for its file: the edges come from its lines, they just have somewhere to point now.
    Recovered deps go through their `#if` kind and the build flags like any card dep.
    -> number of references placed."""
    pending = graph.get("pending") or []
    split = graph.get("ref_split")
    if not pending or split is None:
        return 0
    nodes = graph["nodes"]
    # one index over every node, per root (longest prefix first; '' = the default root)
    prefixes = sorted({p for p in graph.get("prefixes", [""]) if p}, key=len, reverse=True)
    ids_p, base_p = {}, {}
    for i in nodes:
        pre = next((p for p in prefixes if i.startswith(p)), "")
        rel = i[len(pre):]
        ids_p.setdefault(pre, set()).add(rel)
        base_p.setdefault(pre, {}).setdefault(rel.split("/")[-1], []).append(rel)

    def place(raw, nid):
        pre, rest = split(raw, nid)
        hit = _resolve_tok(rest, ids_p.get(pre, set()), base_p.get(pre, {}))
        return pre + hit if hit else None

    ev = flag_evaluator(flags) if flags else None
    flag_info = graph.setdefault("flag_info", {"flags": list(flags or []), "dropped": [], "unknown": []})
    placed, left = 0, []
    new_deps = {}
    for what, nid, raw, extra in pending:
        tgt = place(raw, nid)
        if tgt is None or tgt == nid:
            left.append((what, nid, raw, extra))
            continue
        placed += 1
        n = nodes[nid]
        if what == "dep":
            new_deps.setdefault(nid, []).append((tgt, edge_condition(extra), raw))
        elif what == "pair":
            if tgt not in n["pair"]:
                n["pair"].append(tgt)
        else:
            n["seams"][extra]["target_id"] = tgt
    placed_raw = set()
    for nid, items in new_deps.items():
        n = nodes[nid]
        deps, conds, plain = set(), {}, set()
        for tgt, cond, raw in items:
            placed_raw.add((nid, raw))
            if cond is None:
                plain.add(tgt)
            else:
                conds[tgt] = f"{conds[tgt]} || {cond}" if tgt in conds else cond
            deps.add(tgt)
        for d in plain:
            conds.pop(d, None)
        _apply_flags(nid, deps, conds, ev, flag_info)
        old = set(n["deps"])
        old_conds = n.setdefault("dep_conds", {})
        for d in deps:
            if d in old and d not in old_conds:
                continue                      # already a plain edge: stays plain
            if d in old:                      # both conditional -> either condition
                if d in conds:
                    old_conds[d] = f"{old_conds[d]} || {conds[d]}"
                else:
                    old_conds.pop(d, None)
            elif d in conds:
                old_conds[d] = conds[d]
            old.add(d)
        n["deps"] = sorted(old)
    graph["unresolved"] = [u for u in graph["unresolved"] if u not in placed_raw]
    graph["pending"] = left
    indeg = {i: 0 for i in nodes}
    for n in nodes.values():
        for d in n["deps"]:
            if d in indeg:
                indeg[d] += 1
    graph["indeg"] = indeg
    return placed


def _apply_flags(nid, deps, conds, ev, flag_info):
    if ev is None:
        return
    for d, cond in list(conds.items()):
        v = ev.run(cond)
        if v is False:
            deps.discard(d)
            conds.pop(d)
            flag_info["dropped"].append((nid, d, cond))
        elif v is None:
            flag_info["unknown"].append((nid, d, cond))
        else:
            conds.pop(d)                # condition holds for this build -> plain edge


def add_source_nodes(graph, project_root, flags=None, prefix=""):
    """Plan09 step 4 (Vision10 §2): files WITHOUT cards join the graph as nodes (`card: False`),
    their edges straight from the source scan of each language that has one (registry hook
    `source_edges` — C/C++: the include tree). A carded file keeps its card's edges (the card
    is the truth for it). Used by `--file` so `used-by` is the whole tree, not just the zone;
    overview views and --discrepancies stay card-only (pending = "source without card" there).
    `prefix` (REQ-025): ids of a non-default root are `name:path`.
    -> number of nodes added."""
    import stamp_langs
    langs = None
    try:
        langs = stamp_langs.normalize(getattr(load_config_at(project_root), "LANGUAGE", None))
    except Exception:
        langs = None
    nodes = graph["nodes"]
    ev = flag_evaluator(flags) if flags else None
    added = 0
    for name in (langs or stamp_langs.known()):
        try:
            edges = stamp_langs.get(name).source_edges(str(project_root))
        except Exception:
            edges = None
        for src, targets in (edges or {}).items():
            src = prefix + src
            if src in nodes:
                continue
            deps, conds, plain = set(), {}, set()
            for tgt, cond in targets:
                tgt = prefix + tgt
                deps.add(tgt)
                if cond is None:
                    plain.add(tgt)
                else:
                    conds[tgt] = f"{conds[tgt]} || {cond}" if tgt in conds else cond
            for d in plain:
                conds.pop(d, None)
            _apply_flags(src, deps, conds, ev, graph.setdefault("flag_info", {"dropped": [], "unknown": []}))
            deps.discard(src)
            nodes[src] = {"summary": "", "deps": sorted(deps), "seams": [], "dep_conds": conds,
                          "pair": [], "card": False}
            added += 1
    return added


def _reverse(nodes):
    """id -> отсортированный список тех, кто ЗАВИСИТ от него (обратные рёбра)."""
    rdeps = {i: [] for i in nodes}
    for i, n in nodes.items():
        for d in n["deps"]:
            if d in rdeps:
                rdeps[d].append(i)
    return {i: sorted(v) for i, v in rdeps.items()}


def _reverse_seams(nodes):
    """id -> [{from, symbol, kind, shape, why}, ...] — кто объявил Runtime seam НА МЕНЯ как на
    цель. Симметрично _reverse() для deps: строку пишет только зависимая/потребляющая сторона
    (Vision07), обратный вид граф ВЫЧИСЛЯЕТ сам — карточка цели не дублирует его руками."""
    r = {i: [] for i in nodes}
    for i, n in nodes.items():
        for s in n.get("seams", ()):
            t = s.get("target_id")
            if t in r:
                r[t].append({**s, "from": i})
    return {i: sorted(v, key=lambda s: s["from"]) for i, v in r.items()}


def _resolve_id(nodes, want):
    """Точный id, иначе уникальный базовый путь (как в build_graph). None если не нашли/неоднозначно."""
    want = want.strip().lstrip("./")
    if want in nodes:
        return want
    cand = [i for i in nodes if i.split("/")[-1] == want.split("/")[-1]]
    return cand[0] if len(cand) == 1 else None


def _bfs(start, edges, depth):
    """Множество узлов в пределах `depth` рёбер от start по edges (не включая сам start)."""
    seen, frontier = set(), {start}
    for _ in range(depth):
        nxt = set()
        for u in frontier:
            for v in edges.get(u, []):
                if v not in seen and v != start:
                    seen.add(v)
                    nxt.add(v)
        frontier = nxt
        if not frontier:
            break
    return seen


def file_zone(graph, center, depth):
    """Фокус-срез вокруг center: downstream (что тянет) + upstream (кто тянет), <= depth."""
    nodes = graph["nodes"]
    rdeps = _reverse(nodes)
    deps = {i: n["deps"] for i, n in nodes.items()}
    down = _bfs(center, deps, depth)
    up = _bfs(center, rdeps, depth)
    return {"center": center, "depth": depth, "down": down, "up": up, "rdeps": rdeps}


def format_file_zone(graph, z, verbose=1):
    nodes, rdeps = graph["nodes"], z["rdeps"]
    c = z["center"]

    def carded(i):
        return nodes.get(i, {}).get("card", True)

    def tag(i):
        return i if carded(i) else f"{i} (no card)"

    def line(i):
        s = nodes[i]["summary"]
        return f"{i} — {s}" if verbose >= 1 and s and not cf.is_agent_directive(s) else tag(i)

    def listing(ids, conds):
        """Carded files by name; files without cards by name up to 8, else folded by folder."""
        with_card = [f"{i} [if {conds[i]}]" if conds.get(i) else i for i in ids if carded(i)]
        no_card = [i for i in ids if not carded(i)]
        if len(no_card) <= 8:
            with_card += [f"{i} (no card)" + (f" [if {conds[i]}]" if conds.get(i) else "") for i in no_card]
        else:
            with_card.append(f"+{len(no_card)} without card (by folder): {fold_by_folder(no_card)}")
        return ", ".join(with_card) or "(none)"

    n_nc = sum(1 for n in nodes.values() if not n.get("card", True))
    out = [f"# file: {tag(c)}  (hops {z['depth']}; {len(z['down'])} downstream, {len(z['up'])} upstream)",
           _orient_file(verbose)]
    if n_nc:
        out.append(f"> files without cards are in this slice too (edges from the source scan, "
                   f"{n_nc} such files in the tree); --cards-only hides them")
    out.append("")
    conds = nodes[c].get("dep_conds", {})
    rconds = {i: nodes[i].get("dep_conds", {}).get(c) for i in rdeps[c]}
    out += ["## center", line(c),
            f"  uses -> {listing(nodes[c]['deps'], conds)}",
            f"  used-by <- {listing(rdeps[c], rconds)}"]
    if nodes[c].get("pair"):
        out.append(f"  pair <-> {', '.join(nodes[c]['pair'])}")
    out.append("")

    def section(ids, edges, arrow):
        few = len([i for i in ids if not carded(i)]) <= 8
        for i in sorted(ids):
            if not carded(i) and not few:
                continue
            out.append(line(i))
            if edges.get(i):
                out.append(f"    {arrow} {listing(edges[i], {})}")
        nc = sorted(i for i in ids if not carded(i))
        if nc and not few:
            out.append(f"+{len(nc)} without card (by folder): {fold_by_folder(nc)}")
        if not ids:
            out.append("(none)")

    out.append(f"## downstream (what {c} transitively depends on, <={z['depth']})")
    section(z["down"], {i: nodes[i]["deps"] for i in z["down"]}, "->")
    out += ["", f"## upstream (what transitively depends on {c}, <={z['depth']})"]
    section(z["up"], rdeps, "<-")
    return "\n".join(out)


def find_cycles(nodes):
    """Элементарные циклы в графе зависимостей. -> [[a,b,c,a], ...] (дедуп по ротации)."""
    deps = {i: n["deps"] for i, n in nodes.items()}
    cycles, seen = [], set()

    def canon(cyc):  # cyc без замыкающего повтора; каноним ротацией от мин-элемента
        core = cyc[:-1]
        k = core.index(min(core))
        rot = tuple(core[k:] + core[:k])
        return rot

    stack, onstack = [], set()

    def dfs(u):
        stack.append(u)
        onstack.add(u)
        for v in deps.get(u, []):
            if v == u:
                continue
            if v in onstack:                       # нашли обратное ребро -> цикл
                cyc = stack[stack.index(v):] + [v]
                key = canon(cyc)
                if key not in seen:
                    seen.add(key)
                    cycles.append(list(key) + [key[0]])
            elif v not in visited:
                dfs(v)
        stack.pop()
        onstack.discard(u)
        visited.add(u)

    visited = set()
    for start in sorted(nodes):
        if start not in visited:
            dfs(start)
    return cycles


def _fmt_cycle(cyc):
    """Цепочка цикла с обрамляющими стрелками — показывает, что она замыкается: → A → B → A →."""
    return "→ " + " → ".join(cyc) + " →"


def format_cycles(nodes, cycles):
    out = ["# cycles (circular internal dependencies)", _ORIENT_CYCLES, ""]
    if not cycles:
        out.append("(none — graph is acyclic)")
        return "\n".join(out)
    for cyc in sorted(cycles, key=lambda c: (len(c), c)):
        out.append(_fmt_cycle(cyc))
    out += ["", f"total: {len(cycles)} cycle(s)"]
    return "\n".join(out)


# --- structured views: packages / layers -------------------------------------

def _top_pkg(nid):
    """Верхний пакет узла: '_engine/...' -> '_engine/', корневой файл -> '(root)'."""
    return nid.split("/", 1)[0] + "/" if "/" in nid else "(root)"


def _rel_to(dep, pkg):
    """Путь зависимости относительно пакета (тише); в layers pkg='(root)' -> полный."""
    if pkg == "(root)":
        return dep
    return dep[len(pkg):] if dep.startswith(pkg) else dep


def _cycle_nodes(nodes):
    s = set()
    for cyc in find_cycles(nodes):
        s.update(cyc)
    return s


def _summ(nodes, i, verbose=1):
    if verbose < 1:                        # --verbose 0: только модули+связи, без описаний
        return ""
    s = nodes[i]["summary"]
    return f" — {s}" if s and not cf.is_agent_directive(s) else ""


def _seg(arrow, ids, pkg):
    """Одна сторона рёбер. 1 элемент -> '→ name' (без ×, без скобок);
    ≥2 -> '→ ×N (a · b · c)' (× считает перечисленные в скобках). Симметрично для → и ←."""
    names = [_rel_to(d, pkg) for d in ids]
    if len(names) == 1:
        return f"{arrow} {names[0]}"
    return f"{arrow} ×{len(names)} (" + " · ".join(names) + ")"


def _edge_bits(i, nodes, rdeps, pkg, edges):
    """Строка рёбер узла: '→' (uses, out/inout) и/или '←' (used-by, in/inout)."""
    bits = []
    if edges in ("out", "inout") and nodes[i]["deps"]:
        bits.append(_seg("→", nodes[i]["deps"], pkg))
    if edges in ("in", "inout") and rdeps[i]:
        bits.append(_seg("←", rdeps[i], pkg))
    return "   ".join(bits)


# Маркер шва — CJK-скобки-тег (плотные, визуально сильные, канонически читаются как «важный
# лейбл», не как знак препинания) обёртывают ⇢/⇠ (не →/←!): поиск по обычной стрелке импорта
# НИКОГДА не должен зацепить шов, и наоборот — это два разных символа на уровне кодпоинта, не
# только оформления. Решение зафиксировано в обсуждении 2026-09-14, не окончательное на все
# времена («возможно, потом заведём разные стрелки»), но текущее.
SEAM_OUT_MARK = "【SEAM⇢】"
SEAM_IN_MARK = "【SEAM⇠】"


def _seam_bits(i, nodes, pkg, rseams=None):
    """Строки Runtime seams узла (Plan03/Vision07) — СПИСОК отдельных строк, не одна общая:
    SEAM_OUT_MARK (я объявил связь на цель) / SEAM_IN_MARK (кто-то объявил связь на МЕНЯ как на
    цель — граф ВЫЧИСЛЯЕТ этот вид, карточка цели его не дублирует руками, см. _reverse_seams).
    На ВСЕХ швах одинаково, не только на межостровных (Plan03 pt.4 ревью 2026-09-14) — приложение,
    говорящее само с собой через динамическую загрузку, тоже важный факт, не только межпроектная
    граница. Каждая строка — своя, а не слита с →/← и друг с другом.
    Только резолвнутые в карточку цели; свободный текст без ребра — только в --view seams-mermaid."""
    lines = []
    out = [s for s in nodes[i]["seams"] if s.get("target_id")]
    if out:
        names = [f"{_rel_to(s['target_id'], pkg)} ({s['kind']} — {s['shape']})" for s in out]
        lines.append(f"{SEAM_OUT_MARK} " + " · ".join(names))
    inc = (rseams or {}).get(i, [])
    if inc:
        names = [f"{_rel_to(s['from'], pkg)} ({s['kind']} — {s['shape']})" for s in inc]
        lines.append(f"{SEAM_IN_MARK} " + " · ".join(names))
    return lines


def _compute_layers(nodes):
    """Слой узла: 0 = лист (нет внутр. deps), выше = ближе к точкам входа.
    Обратные рёбра циклов игнорируются (иначе слои не определены)."""
    deps = {i: nodes[i]["deps"] for i in nodes}
    memo, stack = {}, set()

    def lvl(n):
        if n in memo:
            return memo[n]
        stack.add(n)
        best = 0
        for d in deps.get(n, []):
            if d in stack or d not in deps:   # back-edge цикла / чужой id — пропустить
                continue
            best = max(best, lvl(d) + 1)
        stack.discard(n)
        memo[n] = best
        return best

    for n in nodes:
        lvl(n)
    layers = {}
    for n, l in memo.items():
        layers.setdefault(l, []).append(n)
    return layers


def components(nodes):
    """Связные компоненты по НЕОРИЕНТИРОВАННЫМ import-рёбрам ТОЛЬКО, крупные первыми.

    Зачем: в одном дереве законно живут независимые части — второй плагин, или
    JS-фронтенд к нашему же питон-бэкенду. Между ними НЕТ import-ребра, и его
    не должно быть: их связь — рантайм-контракт (тип события, REST-путь), а не
    импорт. Выдумывать такое ребро в графе значило бы показывать догадку как
    факт. Поэтому мы не соединяем компоненты, а НАЗЫВАЕМ их — чтобы «так и
    задумано» отличалось от «связь потерялась».

    Runtime seams НЕ участвуют в этом расчёте (пересмотрено 2026-09-14, было наоборот в первой
    версии Plan03 pt.4): «остров, соединённый швом — уже не остров» СТИРАЕТ ровно тот факт, ради
    которого острова вообще считаются — что это архитектурно РАЗНЫЕ приложения, просто состыкованные
    явной точкой контакта. Правильный ответ — «N честных островов + M швов, которые их соединяют»
    (см. `_seam_bridges`/`_slices`), а не один смазанный компонент. Швы — по-прежнему видны (маркер
    на каждой стороне, отдельная секция отчёта), просто не переопределяют, что такое «остров»."""
    adj = {i: set() for i in nodes}
    for i, n in nodes.items():
        for d in n["deps"]:
            if d in adj:
                adj[i].add(d)
                adj[d].add(i)
    seen, comps = set(), []
    for start in sorted(nodes):
        if start in seen:
            continue
        stack, comp = [start], []
        seen.add(start)
        while stack:
            cur = stack.pop()
            comp.append(cur)
            for nxt in sorted(adj[cur]):
                if nxt not in seen:
                    seen.add(nxt)
                    stack.append(nxt)
        comps.append(sorted(comp))
    return sorted(comps, key=lambda c: (-len(c), c[0]))


def _comp_label(comp):
    """Компонент -> 'top_pkg+top_pkg (N)' — по каким верхним пакетам он лежит."""
    pkgs = []
    for nid in comp:
        p = _top_pkg(nid)
        if p not in pkgs:
            pkgs.append(p)
    return f"{'+'.join(pkgs)} ({len(comp)})"


def _comp_labels(comps):
    """Метки компонентов, гарантированно РАЗЛИЧИМЫЕ.

    Два компонента внутри одного пакета дают одинаковую метку
    ('self_delegate/ (2)' и 'self_delegate/ (1)'), и вывод читается как
    дубликат. Совпавшим дописываем представителя.
    """
    labels = [_comp_label(c) for c in comps]
    seen = {}
    for lb in labels:
        seen[lb] = seen.get(lb, 0) + 1
    return [f"{lb} [{c[0]}]" if seen[lb] > 1 else lb for lb, c in zip(labels, comps)]


def split_components(nodes):
    """(связные части из >1 модуля, одиночные модули без рёбер).

    Разделение осознанное: НЕСКОЛЬКО СВЯЗНЫХ ЧАСТЕЙ — это про архитектуру
    (отдельный плагин, JS-фронтенд к этому же бэкенду), а одиночный файл без
    рёбер — просто ни с чем не связанный файл (скрипт, индекс пакета). Сваливать
    их в один счётчик значит превращать полезное наблюдение в шум: у нас так
    вышло «4 компонента» там, где независимых частей две.
    """
    comps = components(nodes)
    multi = [c for c in comps if len(c) > 1]
    singles = [c[0] for c in comps if len(c) == 1]
    return multi, singles


def _all_seams(nodes):
    """-> [(from, target_label, kind, shape, target_id_or_None), ...], ОДИН раз по всем швам
    проекта, дедуп по (from, target_label, kind, shape). `target_id_or_None` — резолвнутая
    карточка (None = свободный текст вне проекта, не ошибка — см. Vision07). Общий источник для
    секции "## runtime seams" и `--view seams-mermaid`, чтобы дедуп не разъезжался в двух местах."""
    seen, out = set(), []
    for nid in sorted(nodes):
        for s in nodes[nid]["seams"]:
            target_label = s["target_id"] or s["target"]
            key = (nid, target_label, s["kind"], s["shape"])
            if key in seen:
                continue
            seen.add(key)
            out.append((nid, target_label, s["kind"], s["shape"], s.get("target_id")))
    return out


def _seam_bridges(nodes, multi, singles):
    """-> [(label_a, label_b, [kinds]), ...] — швы, которые пересекают ГРАНИЦУ import-компонента
    (пересмотрено 2026-09-14: components() больше не смешивает швы с импортами при подсчёте
    островов — «остров, соединённый швом» стирал бы ровно тот факт, что это архитектурно РАЗНЫЕ
    приложения). Дедуп по неупорядоченной паре меток компонентов + собранный по ней набор Kind.
    Одиночный файл (без единого импорта) — тоже кластер сам по себе, шов до него — тоже мост."""
    labels = _comp_labels(multi)
    cluster_of = {}
    for c, lb in zip(multi, labels):
        for nid in c:
            cluster_of[nid] = lb
    for nid in singles:
        cluster_of[nid] = nid
    bridges = {}
    for nid, n in nodes.items():
        for s in n["seams"]:
            t = s.get("target_id")
            if t is None or nid not in cluster_of or t not in cluster_of:
                continue
            ca, cb = cluster_of[nid], cluster_of[t]
            if ca == cb:
                continue
            bridges.setdefault(tuple(sorted((ca, cb))), set()).add(s["kind"])
    return [(a, b, sorted(kinds)) for (a, b), kinds in sorted(bridges.items())]


def _slices(graph, disp_label):
    """Общий хвост всех видов: hotspots + runtime seams + cycles + unresolved."""
    nodes, indeg = graph["nodes"], graph["indeg"]
    multi, singles = split_components(nodes)
    bridges = _seam_bridges(nodes, multi, singles)
    out = ["", "## hotspots"]
    ep = [f"{i} ← ×{indeg[i]}" for i in sorted(nodes, key=lambda i: (-indeg[i], i)) if indeg[i] > 0][:8]
    out.append("- most depended-on: " + (" · ".join(ep) if ep else "(none)"))
    # Листья — предлагаемый ПОРЯДОК ЧТЕНИЯ, поэтому при нескольких независимых
    # частях один общий список врёт: он подсовывает файлы чужой части как начало
    # чтения нашей. Разносим по частям; одиночные файлы идут отдельной строкой,
    # потому что они и лист, и корень одновременно — в порядке чтения им не место.
    if len(multi) > 1:
        labels = _comp_labels(multi)
        out.append(f"- independent parts: {len(multi)} — " + " · ".join(labels))
        for c, lb in zip(multi, labels):
            cl = sorted(i for i in c if not nodes[i]["deps"])
            out.append(f"- leaves in {lb}: " + (" · ".join(cl) if cl else "(none)"))
    else:
        leaves = sorted(i for i, n in nodes.items()
                        if not n["deps"] and i not in set(singles))
        out.append("- leaves (no deps): " + (" · ".join(leaves) if leaves else "(none)"))
    if singles:
        out.append(f"- isolated files ({len(singles)}, no import edge either way): "
                   + " · ".join(sorted(singles)))
    # Отдельный факт от «independent parts» выше (пересмотрено 2026-09-14): части считаются
    # ТОЛЬКО по импортам, честно; швы, которые их всё же связывают в рантайме, — не переопределяют
    # счётчик островов, а перечисляются здесь, рядом, чтобы «2 приложения» не терялось за «1 связь».
    if bridges:
        blines = [f"{a} {SEAM_OUT_MARK} {b} ({'/'.join(kinds)})" for a, b, kinds in bridges]
        out.append(f"- runtime seams bridging parts: {len(bridges)} — " + " · ".join(blines))

    cycles = find_cycles(nodes)
    out += ["", f"## cycles ({len(cycles)})"]
    out += (["- " + _fmt_cycle(c) for c in sorted(cycles, key=lambda c: (len(c), c))]
            if cycles else ["(none — acyclic)"])

    seams = _all_seams(nodes)
    out += ["", f"## runtime seams ({len(seams)})"]
    out += ([f"- {frm} {SEAM_OUT_MARK} {target} ({kind} — {shape})"
             for frm, target, kind, shape, _tid in seams]
            if seams else ["(none)"])

    if graph["unresolved"]:
        out += ["", "## unresolved from-file refs (normalize to a card path)"]
        out += [f'- "{raw}" (in {nid})' for nid, raw in sorted(set(graph["unresolved"]))]
    return out


# «Как читать эту карту» — мета-шапка под H1 каждого режима (термстайл красит '>' серым).
# Анатомия записи — единая, чтобы не расходилась между видами; строка entry зависит от --verbose.
_EDGES = ("> edges:  → what it imports · ← what imports it · ×N before (…) = list length "
          "(shown only when >1) · ⟲ = in a cycle · " + SEAM_OUT_MARK + "/" + SEAM_IN_MARK +
          " = Runtime seam I declared/declared on me (kind — shape), own line, NOT an import — "
          "see \"## runtime seams\" below and --view seams-mermaid")
_SEP = "> ---"


def _entry_line(verbose):
    return ("> entry:  - <module> — <one-line summary from the module's card>" if verbose >= 1
            else "> entry:  - <module>   (summaries hidden at --verbose 0; --verbose 1 to show)")


# «other views» — ТОЛЬКО альтернативные режимы карты (исключаем текущий). --edges/--verbose/--file
# это ФИЛЬТРЫ вывода, а не режимы — они идут отдельной строкой «filters».
_VIEW_OPTS = [
    ("depth", "--view depth (by dependency depth: 0=leaves)"),
    ("tree", "--view tree (group by directory tree)"),
    ("seams-mermaid", "--view seams-mermaid (Runtime seams as a mermaid diagram)"),
    ("cycles", "--cycles (circular deps)"),
    ("discrepancies", "--discrepancies (map vs source)"),
]
_FILTERS_MAP = ("> filters:      --edges out|in|inout (which links) · --verbose 0|1 (hide/show summaries) · "
                "--file PATH (focus one module)")


def _other_views(current):
    return "> other views:  " + " · ".join(lbl for key, lbl in _VIEW_OPTS if key != current)


def _nav(current, filters=_FILTERS_MAP):
    """Нижний блок шапки: разделитель + (опц.) фильтры + другие режимы.
    '> ---' отделяет «как читать структуру» от «чем управлять выводом»."""
    parts = [_SEP]
    if filters:
        parts.append(filters)
    parts.append(_other_views(current))
    return "\n".join(parts)


def _orient_tree(verbose):
    return _entry_line(verbose) + "\n" + _EDGES + "\n" + _nav("tree")


def _orient_depth(verbose):
    return ("> depth: 0 = leaves (import nothing internal), higher = closer to entry points\n"
            + _entry_line(verbose) + "\n" + _EDGES + "\n" + _nav("depth"))


def _orient_file(verbose):
    return ("> read: focus around one file — downstream (what it needs) + upstream (who needs it), within --hops\n"
            + _entry_line(verbose) + "\n"
            + _nav("file", "> filters:      --hops N (hops from the file) · --verbose 0|1 (hide/show summaries)"))


_ORIENT_CYCLES = ("> read: each line is a circular import chain — arrows wrap front & back to show it loops\n"
                  + _nav("cycles", None))
_ORIENT_DISCR = ("> read: card↔source gaps — orphan (card, no source) · pending (source, no card) · "
                 "unresolved (dep points nowhere)\n"
                 + _nav("discrepancies", "> filters:      --group-by kind|package|card"))


def format_tree(graph, disp, edges, verbose=1):
    nodes, rdeps, cyc = graph["nodes"], _reverse(graph["nodes"]), _cycle_nodes(graph["nodes"])
    rseams = _reverse_seams(nodes)
    out = [f"# map — {len(nodes)} modules · tree (by directory) · auto-gathered from {disp}",
           _orient_tree(verbose), ""]
    pkgs = {}
    for i in nodes:
        pkgs.setdefault(_top_pkg(i), []).append(i)
    for pkg in sorted(pkgs):
        members = sorted(pkgs[pkg])
        out.append(f"## {pkg} ({len(members)})")
        for i in members:
            label = _rel_to(i, pkg)
            out.append(f"- **{label}**{' ⟲' if i in cyc else ''}{_summ(nodes, i, verbose)}")
            eb = _edge_bits(i, nodes, rdeps, pkg, edges)
            if eb:
                out.append(f"  {eb}")
            for sb in _seam_bits(i, nodes, pkg, rseams):
                out.append(f"  {sb}")
        out.append("")
    return "\n".join(out + _slices(graph, disp))


def format_depth(graph, disp, edges, verbose=1):
    nodes, rdeps, cyc = graph["nodes"], _reverse(graph["nodes"]), _cycle_nodes(graph["nodes"])
    rseams = _reverse_seams(nodes)
    layers = _compute_layers(nodes)
    out = [f"# map — {len(nodes)} modules · depth (0=leaves) · auto-gathered from {disp}",
           _orient_depth(verbose), ""]
    for l in sorted(layers):
        members = sorted(layers[l])
        out.append(f"## depth {l} ({len(members)})")
        for i in members:
            out.append(f"- **{i}**{' ⟲' if i in cyc else ''}{_summ(nodes, i, verbose)}")
            eb = _edge_bits(i, nodes, rdeps, "(root)", edges)  # слои cross-cutting -> пути полные
            if eb:
                out.append(f"  {eb}")
            for sb in _seam_bits(i, nodes, "(root)", rseams):
                out.append(f"  {sb}")
        out.append("")
    return "\n".join(out + _slices(graph, disp))


_MERMAID_ID_RE = re.compile(r"[^A-Za-z0-9_]")


def _mermaid_id(name):
    """Mermaid node id — сборка ОДНОРАЗОВАЯ (Plan03/Vision07: мермейд как формат ГЕНЕРАЦИИ, не
    хранения), поэтому санитизация id не должна пережить между запусками — просто уникальна
    внутри этого одного вывода."""
    return "n_" + _MERMAID_ID_RE.sub("_", name)


def format_seams_mermaid(graph):
    """Мермейд-диаграмма ВСЕХ Runtime seams в проекте (через `_all_seams`, тот же дедуп, что у
    секции "## runtime seams") — отдельный сгенерированный вид (не хранение, см. Vision07),
    дёшево пересобираемый каждый раз. Свободнотекстовые (нерезолвленные) цели тоже попадают
    сюда как узлы — это единственное место, где они видны (в --view tree/depth участвуют
    только резолвленные, см. _seam_bits)."""
    edges = _all_seams(graph["nodes"])
    if not edges:
        return "# runtime seams — none found in any card"
    out = ["# runtime seams", "", "```mermaid", "graph LR"]
    for a, b, kind, shape, _tid in edges:
        label = f"{kind} — {shape}"
        out.append(f'    {_mermaid_id(a)}["{a}"] -.->|"{label}"| {_mermaid_id(b)}["{b}"]')
    out.append("```")
    return "\n".join(out)


# --- discrepancies digest: "map vs reality" ----------------------------------
# СБОР и ПОДАЧА разделены нарочно: collect_* отдаёт плоский типизированный список,
# group_by + _DISCR_KEYS решают КАК его резать. Новую ось группировки добавить =
# дописать одну строку в _DISCR_KEYS; переставить — сменить --group-by. Формат не трогаем.

Discrepancy = namedtuple("Discrepancy", "kind card ref pkg detail")


def collect_discrepancies(graph, project_root, roots=None):
    """Плоский список расхождений карты и дерева исходников (БЕЗ группировки):
    - orphan     — карточка есть, исходника нет;
    - pending    — dep-ссылка на реальный исходник, у которого ещё нет карточки;
    - unresolved — dep-ссылка не легла ни на карточку, ни на существующий исходник."""
    items = []
    nodes = graph["nodes"]
    if roots is not None and roots.multi:           # REQ-025: each id against its own root
        def src_of(nid):
            return roots.source_of_id(nid)

        def tok_path(nid, tok):
            r, rest = roots.resolve_ref(tok, roots.root_of_id(nid)[0])
            return r.path / rest
    else:
        def src_of(nid):
            return None if project_root is None else project_root / nid

        def tok_path(nid, tok):
            return None if project_root is None else project_root / tok
    for nid in sorted(nodes):                       # orphan: карта без исходника
        if src_of(nid) is not None and not src_of(nid).exists():
            items.append(Discrepancy("orphan", nid, None, _top_pkg(nid),
                                     "card without source file"))
    for nid, raw in sorted(set(graph["unresolved"])):   # pending / unresolved
        parts = raw.split()
        tok = (parts[0] if parts else raw).strip().lstrip("./")
        if tok_path(nid, tok) is not None and tok_path(nid, tok).exists():
            items.append(Discrepancy("pending", nid, raw, _top_pkg(nid),
                                     "dep on a source file that has no card yet"))
        else:
            items.append(Discrepancy("unresolved", nid, raw, _top_pkg(nid),
                                     "dep ref matches neither a card nor a source file"))
    return items


def group_by(items, key):
    """items -> {key_value: [items]} (dict сохраняет порядок первого появления ключа)."""
    out = {}
    for it in items:
        out.setdefault(key(it), []).append(it)
    return out


# реестр осей группировки — добавить ось = одна строка здесь
_DISCR_KEYS = {
    "kind": lambda d: d.kind,
    "package": lambda d: d.pkg,
    "card": lambda d: d.card,
}
_DISCR_ORDER = {"orphan": 0, "pending": 1, "unresolved": 2}   # осмысленный порядок вместо алфавита


def format_discrepancies(items, group="kind", note=None):
    kinds = ("orphan", "pending", "unresolved")
    counts = {k: sum(1 for d in items if d.kind == k) for k in kinds}
    head = (f"# discrepancies — {len(items)} total "
            f"({counts['orphan']} orphan · {counts['pending']} pending · {counts['unresolved']} unresolved)")
    # `note` — НАБЛЮДЕНИЕ, а не расхождение (сейчас: карта из нескольких
    # независимых компонентов). Осознанно НЕ типизированная находка: несколько
    # компонентов — законная архитектура, а не дефект, и превращать её в
    # находку значило бы навсегда убрать «none (map matches reality)» с
    # здорового полиглотного проекта и раздуть счётчики. Поэтому строка идёт
    # рядом со сводкой и не участвует в подсчёте.
    if not items:
        return "# discrepancies — none (map matches reality)" + (f"\n{note}" if note else "")

    keyfn = _DISCR_KEYS.get(group, _DISCR_KEYS["kind"])
    grouped = group_by(items, keyfn)
    # порядок групп: для kind — смысловой, иначе алфавит
    gkeys = (sorted(grouped, key=lambda k: _DISCR_ORDER.get(k, 99)) if group == "kind"
             else sorted(grouped))
    out = [head] + ([note] if note else []) + [_ORIENT_DISCR, ""]
    for g in gkeys:
        rows = grouped[g]
        out.append(f"## {g} ({len(rows)})")
        for d in sorted(rows, key=lambda d: (d.card, d.ref or "")):
            tag = "" if group == "kind" else f"[{d.kind}] "   # не дублируем ось-заголовок
            ref = f' → "{d.ref}"' if d.ref else ""
            out.append(f"- {tag}{d.card}{ref} — {d.detail}")
        out.append("")
    return "\n".join(out).rstrip()


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")  # карт-сводки бывают с юникодом (→, кириллица)
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Flat project topology from __map/ cards", add_help=False)
    ap.add_argument("-h", "--help", action="help", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    ap.add_argument("--cards-dir", type=Path, default=None,
                    help="карточки. По умолч.: корень из конфига -> CONFIG__TOOLS.MAP_DIR (от __HQ), "
                         "нет ключа -> <root>/__map; явный --project-root -> <root>/__map")
    ap.add_argument("--project-root", type=Path, default=None,
                    help="корень проекта. Не задан -> неявно CONFIG__TOOLS.PROJECT_ROOT своего __HQ "
                         "(должен существовать). '@' -> то же явно, без проверки. Литерал -> буквально.")
    ap.add_argument("--json", action="store_true", help="выдать граф как JSON вместо плоского текста")
    ap.add_argument("--file", metavar="PATH", default=None,
                    help="фокус-срез вокруг файла: что он тянет (downstream) + кто тянет его (upstream)")
    ap.add_argument("--hops", type=int, default=1,
                    help="радиус среза в рёбрах от --file (по умолч. 1; работает только с --file)")
    ap.add_argument("--cycles", action="store_true",
                    help="детекция циклических зависимостей, вывод цепочками A → B → C → A")
    ap.add_argument("--discrepancies", action="store_true",
                    help="свод «карта vs реальность»: orphan (карта без исходника) + "
                         "pending (исходник без карточки) + unresolved (ссылка в никуда)")
    ap.add_argument("--group-by", choices=["kind", "package", "card"], default="kind",
                    help="ось группировки свода --discrepancies (по умолч. kind)")
    ap.add_argument("--view", choices=["tree", "depth", "seams-mermaid"], default="tree",
                    help="структура карты: tree (по дереву каталогов, дефолт) | depth (0=листья→точки входа) | "
                         "seams-mermaid (Runtime seams всего проекта одной мермейд-диаграммой)")
    ap.add_argument("--edges", choices=["out", "in", "inout"], default="inout",
                    help="какие рёбра печатать: out (только '→') | in (только '←') | "
                         "inout (обе стороны, дефолт)")
    ap.add_argument("--flags", default=None, metavar="A,B,!C",
                    help="C/C++: graph of ONE build. Edges whose #if condition is false for these "
                         "flags are dropped. A flag ON switches OFF its family (GGML_USE_CUDA -> other "
                         "GGML_USE_* off); '!X' = explicitly off; other names stay unknown (edge kept, "
                         "listed in the header). Example: --flags GGML_USE_CUDA,GGML_USE_VULKAN")
    ap.add_argument("--cards-only", action="store_true",
                    help="--file: only files that have cards (default: files without cards join the "
                         "slice with edges from the source scan — C/C++ include tree)")
    ap.add_argument("--verbose", type=int, default=1, metavar="N",
                    help="0 = только модули и связи (описания скрыты) | 1 = с описаниями (дефолт)")
    args = ap.parse_args()

    # REQ-025: several roots in the config and none named -> one graph over all of them.
    roots = multi_roots(args.project_root, args.cards_dir)
    # С явным --cards-dir корень нужен только --discrepancies — не требуем его зря (как и раньше).
    if roots is not None:
        cards_dir = roots.default.cards_dir
    elif args.cards_dir and not str(args.project_root or "").startswith("@"):
        cards_dir = args.cards_dir.resolve()
    else:
        cards_dir = resolve_cards_dir(args.cards_dir, args.project_root, resolve_project_root(args.project_root))
    if not cards_dir.exists():
        print(f"cards dir not found: {cards_dir}", file=sys.stderr)
        sys.exit(1)

    flags = [f for f in (args.flags or "").replace(" ", ",").split(",") if f]
    skip = () if roots is not None or args.project_root is None else \
        other_roots_cards(resolve_project_root(args.project_root), cards_dir)
    graph = build_graph(cards_dir, flags or None, roots, skip)
    if not graph["nodes"]:
        print(f"no cards in {cards_dir}")
        sys.exit(0)
    if flags and not args.json:
        fi = graph["flag_info"]
        print(f"> build flags: {', '.join(flags)} — dropped {len(fi['dropped'])} conditional edge(s), "
              f"kept {len(fi['unknown'])} with an undecidable condition"
              + ("".join(f"\n>   ? {a} -> {b} [if {c}]" for a, b, c in fi["unknown"][:15])))

    if args.cycles:
        print(termstyle.md(format_cycles(graph["nodes"], find_cycles(graph["nodes"]))))
        return

    if args.discrepancies:
        items = collect_discrepancies(graph, None if roots else resolve_project_root(args.project_root), roots)
        multi, singles = split_components(graph["nodes"])
        bridges = _seam_bridges(graph["nodes"], multi, singles)
        # Наблюдение, не находка (см. format_discrepancies). В --json НЕ кладём:
        # там контракт — плоский список расхождений, и объект другой природы
        # сломал бы любого читателя. Одиночные файлы этой строки НЕ вызывают:
        # они не архитектура, а просто несвязанные файлы (см. split_components).
        notes = []
        if len(multi) > 1:
            notes.append(f"> note: the map has {len(multi)} independent parts — "
                          + " · ".join(_comp_labels(multi))
                          + ". No import edge between them; if that is by design (a separate "
                            "plugin, a JS front end to this backend) their link is a runtime "
                            "contract, not an import — document it and link both cards' Doc links.")
        if bridges:
            blines = [f"{a} {SEAM_OUT_MARK} {b} ({'/'.join(kinds)})" for a, b, kinds in bridges]
            notes.append(f"> note: {len(bridges)} Runtime seam(s) bridge otherwise-disconnected "
                          "parts (still not import edges — parts are counted by import only) — "
                          + " · ".join(blines) + ".")
        note = "\n".join(notes) if notes else None
        if args.json:
            print(json.dumps([d._asdict() for d in items], ensure_ascii=False, indent=2))
        else:
            print(termstyle.md(format_discrepancies(items, group=args.group_by, note=note)))
        return

    if args.file:
        want = args.file
        if roots is not None:
            import project_roots
            if not args.cards_only:
                for r in roots.all:
                    add_source_nodes(graph, r.path, flags or None, r.prefix)
                resolve_pending(graph, flags or None)
            r, abs_path = project_roots.locate(roots, want)
            if r is not None and (abs_path.exists() or os.path.isabs(want)):
                want = r.prefix + project_roots.rel_in(r, abs_path)
        elif not args.cards_only:
            root = resolve_project_root(args.project_root)
            if root is not None:
                add_source_nodes(graph, root, flags or None)
                resolve_pending(graph, flags or None)
        center = _resolve_id(graph["nodes"], want)
        if not center:
            print(f"--file: '{args.file}' — no such card (need a root-relative path or a unique basename)",
                  file=sys.stderr)
            sys.exit(1)
        z = file_zone(graph, center, max(1, args.hops))
        if args.json:
            nc = sorted(i for i in (z["down"] | z["up"] | {center})
                        if not graph["nodes"][i].get("card", True))
            print(json.dumps({"center": center, "depth": z["depth"],
                              "downstream": sorted(z["down"]), "upstream": sorted(z["up"]),
                              "no_card": nc},
                             ensure_ascii=False, indent=2))
        else:
            print(termstyle.md(format_file_zone(graph, z, args.verbose)))
        return

    if args.json:
        print(json.dumps({"nodes": graph["nodes"], "unresolved": graph["unresolved"]},
                         ensure_ascii=False, indent=2))
        return

    if args.view == "seams-mermaid":
        print(format_seams_mermaid(graph))
        return

    disp = cards_dir.as_posix()   # полный путь к папке карточек (видно, откуда собрана карта)
    if roots is not None:
        disp += " + " + ", ".join(f"{r.name}={r.cards_dir.as_posix()}" for r in roots.all[1:])
    if args.view == "depth":
        print(termstyle.md(format_depth(graph, disp, args.edges, args.verbose)))
    else:
        print(termstyle.md(format_tree(graph, disp, args.edges, args.verbose)))


if __name__ == "__main__":
    main()
