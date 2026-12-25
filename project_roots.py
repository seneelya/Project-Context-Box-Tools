"""Named source roots (REQ-025): one HQ, one copy of the tools, several source trees.

Not a CLI. The tools import it to learn WHICH source root a file belongs to, where that root's
cards live and which settings apply to it. Read by: graph_from_cards (shared resolvers of the card
tools), make_interface_card, validate_cards, check_cards_freshness, collect_card_bundle,
get_codeblock, find_code_usage, show_pyfile_api, replace_in_files, check_doc_names.

Config (`CONFIG__TOOLS.py`, both keys optional):

    PROJECT_ROOT  = r"Y:\\proj"                              # the old key: the DEFAULT root
    PROJECT_ROOTS = {
        "main":    r"Y:\\proj",                              # a path ...
        "blender": {"path": r"Y:\\src\\blender",              # ... or a dict: path + own settings
                    "LANGUAGE": "cpp", "STAMP_DIRS": ["source/blender/editors"]},
    }

- No `PROJECT_ROOTS` -> one root, exactly the old behaviour (nothing here changes a thing).
- The default root is `PROJECT_ROOT`, named `main`. Without `PROJECT_ROOT`, `PROJECT_ROOTS` must
  have `main`. Both given with different paths -> ConfigError (never a silent pick).
- The default root keeps its cards where they always were (`MAP_DIR`, ids = paths from the root).
  Any other root R: cards in `<MAP_DIR>/R/`, and a reference to its file from ANOTHER root is
  written `R:path` (`blender:source/x.cc`; `CARD_FORMAT.ROOT_REF_SEP`). Inside one root a path
  stays bare, as before.
- A root's own settings (ROOT_KEYS) win over the shared value of the same key; a key the root
  doesn't set comes from the shared config.
- A file picks its root by its absolute path (the longest root containing it). A relative path:
  the default root first, then the others in config order (`candidates`).
"""

import os
import re
import sys
from pathlib import Path

DEFAULT_NAME = "main"
REF_SEP = ":"
# Settings a root may set for itself; any other key in a root's dict is an error.
ROOT_KEYS = ("LANGUAGE", "TEST_DIRS", "BLACKLIST_DIRS", "DECL_BACKEND",
             "CPP_INCLUDE_DIRS", "CPP_STRIP_MACROS", "CPP_WRAPPER_MACROS", "CPP_PAIRS",
             "STAMP_DIRS", "GLSL_INCLUDE_DIRS", "GLSL_HOST")
# >= 2 chars: a Windows drive letter (`C:`) is never a root prefix.
_NAME_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]+$")

HQ = Path(__file__).resolve().parent.parent      # <HQ>/tools/project_roots.py


class ConfigError(Exception):
    """CONFIG__TOOLS.PROJECT_ROOT(S) contradict each other or name an impossible root."""


def _norm(p):
    return os.path.normcase(os.path.abspath(str(p)))


def _inside(child, parent):
    """child (path) is parent or lies below it (normcased, absolute strings)."""
    return child == parent or child.startswith(parent.rstrip(os.sep) + os.sep)


class Root:
    """One source root: name, absolute path, where its cards live, its own settings."""

    def __init__(self, name, path, cards_dir, default, overrides):
        self.name = name
        self.path = Path(path)
        self.cards_dir = Path(cards_dir)
        self.default = default
        self.overrides = dict(overrides)

    @property
    def prefix(self):
        """'' for the default root (ids unchanged), 'name:' for any other."""
        return "" if self.default else self.name + REF_SEP

    def __repr__(self):
        return f"Root({self.name!r}, {str(self.path)!r}{', default' if self.default else ''})"


class Settings:
    """The shared config seen through one root: the root's own keys first, then the module."""

    def __init__(self, base, overrides):
        self._base = base
        self._over = overrides

    def __getattr__(self, key):
        if key in self._over:
            return self._over[key]
        if self._base is None:
            raise AttributeError(key)
        return getattr(self._base, key)


class Roots:
    def __init__(self, roots):
        self.all = roots                     # default first, then config order
        self.default = roots[0] if roots else None
        self._by_name = {r.name: r for r in roots}

    @property
    def multi(self):
        return len(self.all) > 1

    def names(self):
        return list(self._by_name)

    def by_name(self, name):
        return self._by_name.get(name)

    def exact(self, path):
        """The root whose path IS `path`, or None."""
        n = _norm(path)
        return next((r for r in self.all if _norm(r.path) == n), None)

    def for_path(self, path):
        """Root containing an ABSOLUTE path (the longest one), or None."""
        n = _norm(path)
        best = None
        for r in self.all:
            rp = _norm(r.path)
            if _inside(n, rp) and (best is None or len(rp) > len(_norm(best.path))):
                best = r
        return best

    def candidates(self, rel):
        """Roots under which a RELATIVE path exists: default first, then config order."""
        return [r for r in self.all if (r.path / rel).exists()]

    def split(self, tok):
        """'blender:source/x.cc' -> (Root blender, 'source/x.cc'); anything else -> (None, tok).
        Only a configured root name counts: `http://x`, `C:\\x`, `std::x` stay plain text."""
        head, sep, rest = tok.partition(REF_SEP)
        if sep and head in self._by_name and not rest.startswith(REF_SEP):
            return self._by_name[head], rest
        return None, tok

    def resolve_ref(self, tok, own=None):
        """A card reference -> (root, path inside it): `R:path` -> R, a bare path -> `own`
        (the card's own root), else the default root."""
        r, rest = self.split(tok)
        return (r, rest) if r else (own or self.default, tok)

    def ref_of(self, root, rel):
        """How a card of `root` is referred to: its graph id ('' prefix for the default root)."""
        return root.prefix + rel

    def root_of_id(self, nid):
        """Graph id -> (root, path inside it)."""
        r, rest = self.split(nid)
        return (r, rest) if r else (self.default, nid)

    def source_of_id(self, nid):
        r, rest = self.root_of_id(nid)
        return r.path / rest

    def card_of_id(self, nid):
        r, rest = self.root_of_id(nid)
        return r.cards_dir / (rest + ".md")

    def skip_dirs(self, root):
        """Card folders of OTHER roots that sit inside `root.cards_dir` (the default map holds
        `<MAP_DIR>/<name>/`): a walk over `root`'s cards must leave them out."""
        own = _norm(root.cards_dir)
        return [r.cards_dir for r in self.all
                if r is not root and _inside(_norm(r.cards_dir), own) and _norm(r.cards_dir) != own]

    def iter_cards(self, root, pattern="*.md"):
        """Card files of one root, sorted (other roots' card folders left out)."""
        skip = [_norm(s) for s in self.skip_dirs(root)]
        base = root.cards_dir
        if not base.is_dir():
            return []
        return sorted(p for p in base.rglob(pattern)
                      if not any(_inside(_norm(p), s) for s in skip))

    def settings(self, root, base):
        return Settings(base, root.overrides) if root.overrides else base


def _abs_map(cfg, default_path):
    map_dir = getattr(cfg, "MAP_DIR", None)
    if not map_dir:
        return Path(default_path) / "__map"           # schema-1 copy: legacy <root>/__map
    p = Path(map_dir)
    return p if p.is_absolute() else (HQ / p).resolve()


def _entry(name, value):
    """-> (path string, overrides) of one PROJECT_ROOTS entry."""
    if isinstance(value, (str, os.PathLike)):
        return str(value), {}
    if isinstance(value, dict):
        if "path" not in value:
            raise ConfigError(f"PROJECT_ROOTS[{name!r}] has no 'path'")
        extra = sorted(k for k in value if k != "path" and k not in ROOT_KEYS)
        if extra:
            raise ConfigError(f"PROJECT_ROOTS[{name!r}]: unknown key(s) {extra} — a root may set "
                              f"only {list(ROOT_KEYS)}")
        return str(value["path"]), {k: v for k, v in value.items() if k != "path"}
    raise ConfigError(f"PROJECT_ROOTS[{name!r}] must be a path or a dict with 'path', "
                      f"not {type(value).__name__}")


def build(cfg):
    """Roots from a config module (or any object with the same attributes). Raises ConfigError.
    No PROJECT_ROOTS -> one root (the old PROJECT_ROOT, possibly None/relative — the callers keep
    their own old checks for it)."""
    single = getattr(cfg, "PROJECT_ROOT", None) or None
    named = getattr(cfg, "PROJECT_ROOTS", None)
    if not named:
        if single is None:
            return Roots([])
        return Roots([Root(DEFAULT_NAME, Path(single).resolve(), _abs_map(cfg, Path(single).resolve()),
                           True, {})])
    if not isinstance(named, dict):
        raise ConfigError(f"PROJECT_ROOTS must be a dict {{name: path}}, not {type(named).__name__}")

    entries = {}
    for name, value in named.items():
        if not isinstance(name, str) or not _NAME_RE.match(name):
            raise ConfigError(f"PROJECT_ROOTS: bad root name {name!r} — a letter, then letters, digits, "
                              f"'_' or '-', at least 2 characters (it becomes a card prefix 'name:')")
        path, over = _entry(name, value)
        if not os.path.isabs(path):
            raise ConfigError(f"PROJECT_ROOTS[{name!r}] = {path!r} is relative — give an absolute path")
        entries[name] = (Path(path).resolve(), over)

    if single is not None:
        default_path = Path(single).resolve()
        if not os.path.isabs(str(single)):
            raise ConfigError(f"PROJECT_ROOT = {single!r} is relative, and PROJECT_ROOTS is set — make "
                              f"PROJECT_ROOT absolute, or delete it and name the default root "
                              f"PROJECT_ROOTS[{DEFAULT_NAME!r}]")
        if DEFAULT_NAME in entries and _norm(entries[DEFAULT_NAME][0]) != _norm(default_path):
            raise ConfigError(f"PROJECT_ROOT ({default_path}) and PROJECT_ROOTS[{DEFAULT_NAME!r}] "
                              f"({entries[DEFAULT_NAME][0]}) disagree — the default root is one folder: "
                              f"keep one of them, or make them equal")
        over = entries.pop(DEFAULT_NAME, (default_path, {}))[1]
    else:
        if DEFAULT_NAME not in entries:
            raise ConfigError(f"PROJECT_ROOTS has no {DEFAULT_NAME!r} and there is no PROJECT_ROOT — "
                              f"which root is the default? Name it {DEFAULT_NAME!r}")
        default_path, over = entries.pop(DEFAULT_NAME)

    default_cards = _abs_map(cfg, default_path)
    roots = [Root(DEFAULT_NAME, default_path, default_cards, True, over)]
    for name, (path, over) in entries.items():
        if not path.is_dir():
            sys.stderr.write(f"Warning: CONFIG__TOOLS.PROJECT_ROOTS[{name!r}] ({path}) is not a "
                             f"directory — root skipped\n")
            continue
        roots.append(Root(name, path, default_cards / name, False, over))

    for i, a in enumerate(roots):
        for b in roots[i + 1:]:
            na, nb = _norm(a.path), _norm(b.path)
            if na == nb:
                raise ConfigError(f"roots {a.name!r} and {b.name!r} are the same folder ({a.path})")
            if _inside(na, nb) or _inside(nb, na):
                inner, outer = (a, b) if _inside(na, nb) else (b, a)
                raise ConfigError(f"root {inner.name!r} ({inner.path}) lies inside root {outer.name!r} "
                                  f"({outer.path}) — nested roots are not supported")
    for r in roots[1:]:
        clash = default_path / r.name
        if clash.exists():
            raise ConfigError(f"root name {r.name!r} is also a top-level entry of the default root "
                              f"({clash}) — its cards would mix with that folder's cards in "
                              f"{default_cards / r.name}; rename the root")
    return Roots(roots)


_CACHE = {}


def load(cfg=None, exit_on_error=True):
    """Roots of a config (default: this HQ's own `CONFIG__TOOLS`, None when it's missing -> no roots).
    A contradiction -> `Error: CONFIG__TOOLS: ...` on stderr and exit 2 (or ConfigError)."""
    if cfg is None:
        try:
            import CONFIG__TOOLS as cfg   # noqa: PLC0415 — the tool's own config (sys.path[0])
        except Exception:
            return Roots([])
    key = id(cfg)
    if key not in _CACHE:
        try:
            _CACHE[key] = build(cfg)
        except ConfigError as e:
            if not exit_on_error:
                raise
            sys.stderr.write(f"Error: CONFIG__TOOLS: {e}\n")
            sys.exit(2)
    return _CACHE[key]


# --- the root of the current run (settings read deep inside, with no path at hand) -------------

_ACTIVE = None


def activate(root):
    """The root this run works on (its settings feed the C/C++ macro cut of the reader)."""
    global _ACTIVE
    _ACTIVE = root


def active_setting(key, default):
    """A per-root key of the active root, else `default` (the caller's shared value)."""
    if _ACTIVE is not None and key in _ACTIVE.overrides:
        return _ACTIVE.overrides[key]
    return default


def pick_relative(roots, rel, warn_prefix=""):
    """A relative path in a multi-root project -> (root, absolute path) or (None, None).
    Default root first, then the others; a hit in several -> the first wins + a warning."""
    hits = roots.candidates(rel)
    if not hits:
        return None, None
    if len(hits) > 1:
        sys.stderr.write(f"{warn_prefix}Warning: '{rel}' exists in several roots "
                         f"({', '.join(r.name for r in hits)}) — using {hits[0].name}; write "
                         f"'{hits[1].name}{REF_SEP}{rel}' or an absolute path for another one.\n")
    return hits[0], hits[0].path / rel


def locate(roots, arg, warn_prefix=""):
    """A file argument of a CLI -> (root, absolute Path) in a multi-root project:
    absolute -> the root containing it; `R:path` -> under R; relative -> pick_relative.
    (None, None) when no root has it (the caller falls back to its old behaviour)."""
    s = str(arg)
    r, rest = roots.split(s)
    if r is not None:
        return r, r.path / rest
    if os.path.isabs(s):
        root = roots.for_path(s)
        return (root, Path(s)) if root else (None, None)
    return pick_relative(roots, s, warn_prefix)


def rel_in(root, path):
    """Path inside a root, '/'-separated."""
    return Path(os.path.abspath(str(path))).relative_to(Path(os.path.abspath(str(root.path)))).as_posix()
