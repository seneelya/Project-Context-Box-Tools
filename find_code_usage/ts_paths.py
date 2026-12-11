"""tsconfig `paths` / `baseUrl` aliases for the TS/JS import tools.

`import x from '@/core/foo'` is a project file, not an npm package: tsconfig maps `@/*` -> `src/*`.
Without this, such imports were treated as external (no graph edge, no consumer).

expand_alias(specifier, from_dir) -> absolute extensionless-or-not base candidates ([] = not an alias).
The caller tries extensions / index files on each candidate (same as for a relative import).
"""

import json
import os
import re
from typing import Dict, List, Optional, Tuple

# (tsconfig path, mtime) -> (patterns, base_url_abs)
_CACHE: Dict[Tuple[str, float], Tuple[List[Tuple[str, List[str]]], Optional[str]]] = {}
_FOUND: Dict[str, Optional[str]] = {}  # dir -> nearest tsconfig.json (or None)
_MAX_EXTENDS = 5


def _strip_jsonc(text: str) -> str:
    """Drop // and /* */ comments (outside strings) and trailing commas."""
    out, i, n, in_str = [], 0, len(text), False
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if c == "\\" and i + 1 < n:
                out.append(text[i + 1])
                i += 2
                continue
            if c == '"':
                in_str = False
            i += 1
        elif c == '"':
            in_str = True
            out.append(c)
            i += 1
        elif text.startswith("//", i):
            while i < n and text[i] != "\n":
                i += 1
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = n if end == -1 else end + 2
        else:
            out.append(c)
            i += 1
    return re.sub(r",(\s*[}\]])", r"\1", "".join(out))


def _read_config(path: str, depth: int = 0):
    """-> (paths dict, paths_dir, base_url_abs) merged along `extends` (child wins)."""
    try:
        with open(path, "r", encoding="utf-8-sig") as fh:
            data = json.loads(_strip_jsonc(fh.read()))
    except (OSError, ValueError):
        return None, None, None
    here = os.path.dirname(path)
    paths = base_url = paths_dir = None
    ext = data.get("extends")
    if isinstance(ext, str) and ext.startswith(".") and depth < _MAX_EXTENDS:
        parent = os.path.normpath(os.path.join(here, ext if ext.endswith(".json") else ext + ".json"))
        paths, paths_dir, base_url = _read_config(parent, depth + 1)
    opts = data.get("compilerOptions") or {}
    if isinstance(opts.get("baseUrl"), str):
        base_url = os.path.normpath(os.path.join(here, opts["baseUrl"]))
    if isinstance(opts.get("paths"), dict):
        paths, paths_dir = opts["paths"], here
    return paths, paths_dir, base_url


def _load(config_path: str):
    key = (config_path, os.path.getmtime(config_path))
    if key not in _CACHE:
        paths, paths_dir, base_url = _read_config(config_path)
        patterns: List[Tuple[str, List[str]]] = []
        # without baseUrl, `paths` targets are relative to the config that declares them
        anchor = base_url or paths_dir
        for pat, targets in (paths or {}).items():
            if isinstance(targets, list) and anchor:
                patterns.append((pat, [os.path.normpath(os.path.join(anchor, t)) for t in targets
                                       if isinstance(t, str)]))
        _CACHE[key] = (patterns, base_url)
    return _CACHE[key]


def _nearest_config(from_dir: str) -> Optional[str]:
    d = os.path.abspath(from_dir)
    start = d
    if start in _FOUND:
        return _FOUND[start]
    found = None
    while True:
        cand = os.path.join(d, "tsconfig.json")
        if os.path.isfile(cand):
            found = cand
            break
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent
    _FOUND[start] = found
    return found


def expand_alias(specifier: str, from_dir: str) -> List[str]:
    """Absolute candidates for a non-relative specifier via the nearest tsconfig; [] if none."""
    if specifier.startswith((".", "/")):
        return []
    config = _nearest_config(from_dir)
    if not config:
        return []
    patterns, base_url = _load(config)
    best: Optional[Tuple[int, List[str]]] = None
    for pat, targets in patterns:
        if "*" in pat:
            prefix, _, suffix = pat.partition("*")
            if (specifier.startswith(prefix) and specifier.endswith(suffix)
                    and len(specifier) >= len(prefix) + len(suffix)):
                star = specifier[len(prefix):len(specifier) - len(suffix)]
                cands = [t.replace("*", star) for t in targets]
                if best is None or len(prefix) > best[0]:
                    best = (len(prefix), cands)
        elif specifier == pat:
            best = (len(pat) + 1, list(targets))
    if best:
        return [os.path.normpath(c) for c in best[1]]
    # no `paths` match: bare specifier may still be root-relative through baseUrl ('src/x')
    if base_url:
        return [os.path.normpath(os.path.join(base_url, specifier))]
    return []
