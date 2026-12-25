#!/usr/bin/env python3
"""Several named source roots in one HQ (REQ-025), end to end through the CLIs.

A throwaway HQ in a temp folder: a copy of the tools (no test/, __dev/, caches) + a generated
`CONFIG__TOOLS.py` with two roots — `main` = a copy of `test/pythonSRC`, `lab` = a copy of
`test/multirootSRC/core` (C++, own LANGUAGE / CPP_INCLUDE_DIRS / STAMP_DIRS). Every tool runs
WITHOUT --project-root / --cards-dir unless the check is about them. The real fixtures and the
tools' own folder are never written. Config contradictions are checked on `project_roots.build`.

    py test/test_multi_root.py
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import types
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_TOOLS = _HERE.parent
sys.path.insert(0, str(_TOOLS))
sys.stdout.reconfigure(encoding="utf-8")

import project_roots  # noqa: E402

PY = sys.executable
FAILS = []


def check(name, ok, detail=""):
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f"\n     {str(detail)[:1500]}"))
    if not ok:
        FAILS.append(name)


CONFIG = '''CONFIG_SCHEMA_VERSION = 3
PROJECT_ROOT = {main!r}
{roots}
MAP_DIR = "__map"
LANGUAGE = "python"
TEST_DIRS = []
BLACKLIST_DIRS = [".git", "__pycache__"]
DOC_SKIP = []
WHITELIST_DIRS = ["*"]
DECL_BACKEND = "auto"
GLSL_INCLUDE_DIRS = []
GLSL_HOST = {{}}
CPP_INCLUDE_DIRS = []
CPP_STRIP_MACROS = []
CPP_WRAPPER_MACROS = []
CPP_PAIRS = {{}}
STAMP_DIRS = []
LOG_ENABLED_TOOLS = []
LOG_DIR = "tools/_logs"
'''


def write_config(hq, main, lab, multi=True):
    roots = (f'PROJECT_ROOTS = {{"lab": {{"path": {str(lab)!r}, "LANGUAGE": "cpp", '
             f'"CPP_INCLUDE_DIRS": ["include"], "STAMP_DIRS": ["include", "src"]}}}}') if multi else ""
    (hq / "tools" / "CONFIG__TOOLS.py").write_text(CONFIG.format(main=str(main), roots=roots),
                                                   encoding="utf-8")
    shutil.rmtree(hq / "tools" / "__pycache__", ignore_errors=True)


def run(hq, tool, *args, cwd=None):
    p = subprocess.run([PY, str(hq / "tools" / tool), *map(str, args)], capture_output=True,
                       text=True, encoding="utf-8", errors="replace", cwd=cwd or str(hq.parent))
    return p.returncode, p.stdout, p.stderr


def config_errors():
    """Contradictions are clear errors, never a silent pick (unit level, no files written)."""
    with tempfile.TemporaryDirectory() as t:
        a, b = Path(t, "a"), Path(t, "b")
        (a / "sub").mkdir(parents=True)
        b.mkdir()
        (a / "lab").mkdir()

        def err(**kw):
            try:
                project_roots.build(types.SimpleNamespace(MAP_DIR="__map", **kw))
            except project_roots.ConfigError as e:
                return str(e)
            return None

        check("config: no PROJECT_ROOTS = one root, as before",
              not project_roots.build(types.SimpleNamespace(PROJECT_ROOT=str(a), MAP_DIR="__map")).multi)
        e = err(PROJECT_ROOT=str(a), PROJECT_ROOTS={"main": str(b)})
        check("config: PROJECT_ROOT vs PROJECT_ROOTS['main'] disagree -> error", e and "disagree" in e, e)
        check("config: equal PROJECT_ROOT and 'main' is fine",
              err(PROJECT_ROOT=str(a), PROJECT_ROOTS={"main": str(a), "bee": str(b)}) is None)
        e = err(PROJECT_ROOTS={"bee": str(b)})
        check("config: no default root -> error", e and "'main'" in e, e)
        e = err(PROJECT_ROOT=str(a), PROJECT_ROOTS={"x": str(b)})
        check("config: one-letter name (a drive letter) -> error", e and "bad root name" in e, e)
        e = err(PROJECT_ROOT=str(a), PROJECT_ROOTS={"bee": "rel/path"})
        check("config: relative path -> error", e and "relative" in e, e)
        e = err(PROJECT_ROOT=str(a), PROJECT_ROOTS={"inner": str(a / "sub")})
        check("config: nested roots -> error", e and "inside" in e, e)
        e = err(PROJECT_ROOT=str(a), PROJECT_ROOTS={"lab": str(b)})
        check("config: name = top-level folder of the default root -> error", e and "top-level" in e, e)
        e = err(PROJECT_ROOT=str(a), PROJECT_ROOTS={"bee": {"path": str(b), "MAP_DIR": "x"}})
        check("config: unknown per-root key -> error", e and "unknown key" in e, e)
        e = err(PROJECT_ROOT=".", PROJECT_ROOTS={"bee": str(b)})
        check("config: relative PROJECT_ROOT next to PROJECT_ROOTS -> error", e and "relative" in e, e)
        r = project_roots.build(types.SimpleNamespace(PROJECT_ROOTS={"main": str(a), "bee": str(b)},
                                                      MAP_DIR=str(Path(t, "map"))))
        check("config: only PROJECT_ROOTS with 'main' works",
              r.multi and r.default.path == a.resolve() and r.by_name("bee").cards_dir == Path(t, "map", "bee"))
        check("refs: `bee:x` is a root prefix, `http://x`, `C:\\x`, `std::x` are not",
              r.split("bee:src/x.cc") == (r.by_name("bee"), "src/x.cc")
              and r.split("http://x")[0] is None and r.split("C:\\x")[0] is None and r.split("std::x")[0] is None)


def main():
    config_errors()
    tmp = Path(tempfile.mkdtemp(prefix="mroot_"))
    try:
        hq, main_root, lab = tmp / "HQ", tmp / "proj", tmp / "lab"
        shutil.copytree(_TOOLS, hq / "tools", ignore=shutil.ignore_patterns(
            "test", "__dev", "_cache", "_logs", "wheels", ".git", "__pycache__", "CONFIG__TOOLS.py"))
        shutil.copytree(_HERE / "pythonSRC", main_root)
        shutil.copytree(_HERE / "multirootSRC" / "core", lab)
        mp = hq / "__map"
        mp.mkdir()
        write_config(hq, main_root, lab)

        # --- the stamp picks the root by the path; cards of `lab` go to __map/lab/ -------------
        rc, out, err = run(hq, "make_interface_card.py", lab / "src" / "vec.cpp", "--cards-dir", mp)
        card = mp / "lab" / "src" / "vec.cpp.md"
        check("stamp: absolute path of the 2nd root -> __map/lab/src/vec.cpp.md", rc == 0 and card.is_file(),
              (rc, err))
        check("stamp: nothing written under the 2nd root itself", not (lab / "__map").exists())
        text = card.read_text(encoding="utf-8") if card.is_file() else ""
        check("stamp: include resolved inside its root (per-root CPP_INCLUDE_DIRS)",
              "include/lab/vec.hpp" in text, text[:1200])
        rc, out, err = run(hq, "make_interface_card.py", "src/world.cpp", "--cards-dir", mp)
        check("stamp: relative path found only in the 2nd root", rc == 0 and (mp / "lab/src/world.cpp.md").is_file(),
              (rc, err))
        rc, out, err = run(hq, "make_interface_card.py", "lab:include/lab/world.hpp", "--cards-dir", mp)
        check("stamp: `lab:path` names the root", rc == 0 and (mp / "lab/include/lab/world.hpp.md").is_file(),
              (rc, err))
        rc, out, err = run(hq, "make_interface_card.py", "lab:include/lab/vec.hpp")
        check("stamp: no --cards-dir = preview, nothing written",
              rc == 0 and "# vec.hpp" in out and not (mp / "lab/include/lab/vec.hpp.md").exists(), (rc, err))
        rc, out, err = run(hq, "make_interface_card.py", "backends/_http.py", "--cards-dir", mp)
        main_card = mp / "backends" / "_http.py.md"
        check("stamp: default root keeps the old place", rc == 0 and main_card.is_file(), (rc, err))

        # --- REQ-027: a card's dep on a file of its root WITHOUT a card (vec.hpp: preview only) ----
        rc, out, err = run(hq, "graph_from_cards.py", "--file", "lab:src/vec.cpp", "--json")
        z = json.loads(out) if rc == 0 else {}
        check("graph --file: card dep on an uncarded file of the 2nd root is placed (`lab:` id)",
              "lab:include/lab/vec.hpp" in z.get("downstream", []) and "lab:include/lab/vec.hpp" in z.get("no_card", []),
              (rc, out[:800], err))
        rc, out, err = run(hq, "graph_from_cards.py", "--file", "lab:include/lab/vec.hpp", "--json")
        z = json.loads(out) if rc == 0 else {}
        check("graph --file: uncarded center of the 2nd root -> carded includer in used-by",
              "lab:src/vec.cpp" in z.get("upstream", []) and "lab:include/lab/world.hpp" in z.get("upstream", []),
              (rc, out[:800], err))
        rc, out, err = run(hq, "graph_from_cards.py", "--file", "lab:src/vec.cpp", "--json", "--cards-only")
        z = json.loads(out) if rc == 0 else {}
        check("graph --file --cards-only: stays card-only", rc == 0 and z.get("downstream") == [], (rc, out[:800], err))

        # --- --all: the default root only; `@lab` -> the 2nd root, its own STAMP_DIRS/LANGUAGE --
        rc, out, err = run(hq, "make_interface_card.py", "--all")
        check("--all: default root, no ORPHAN for the other root's cards", rc == 0 and "ORPHAN" not in err
              and (mp / "backends/chat.py.md").is_file() and not (mp / "lab/src/gen.cpp.md").exists(), err)
        rc, out, err = run(hq, "make_interface_card.py", "--project-root", "@lab", "--all")
        check("--all @lab: stamps the zone of its own STAMP_DIRS in its own language",
              rc == 0 and (mp / "lab/include/lab/vec.hpp.md").is_file()
              and not (mp / "lab/tools/gen.cpp.md").exists() and "cpp" in err and "ORPHAN" not in err, err)
        rc, out, err = run(hq, "make_interface_card.py", "--project-root", "@lab", "--all", "--stale")
        check("--all --stale @lab: runs over its own cards", rc == 0 and "outdated card" in err, err)
        rc, out, err = run(hq, "make_interface_card.py", "--project-root", "@nope", "--all")
        check("@unknown root -> clear error", rc == 2 and "no root 'nope'" in err, err)

        # --- a cross-root runtime seam, written by hand as `lab:path` -----------------------------
        seam = ("\n## Runtime seams\n\n| Target | Symbol | Kind | Shape | Why |\n|---|---|---|---|---|\n"
                "| lab:src/world.cpp | step | registry | dependent | Python drives the C++ step |\n")
        t = main_card.read_text(encoding="utf-8")
        main_card.write_text(t.replace("\n## Salvage", seam + "\n## Salvage") if "\n## Salvage" in t
                             else t.rstrip("\n").rsplit("\n", 1)[0] + "\n" + seam + "\n" + t.rstrip("\n").rsplit("\n", 1)[1] + "\n",
                             encoding="utf-8")

        # --- graph over both roots ---------------------------------------------------------------
        rc, out, err = run(hq, "graph_from_cards.py", "--json")
        g = json.loads(out) if rc == 0 else {"nodes": {}}
        nodes = g["nodes"]
        check("graph: nodes of both roots, 2nd root ids `lab:path`",
              "backends/_http.py" in nodes and "lab:src/vec.cpp" in nodes, sorted(nodes))
        check("graph: edge inside the 2nd root",
              "lab:include/lab/vec.hpp" in nodes.get("lab:src/vec.cpp", {}).get("deps", []), nodes.get("lab:src/vec.cpp"))
        seams = nodes.get("backends/_http.py", {}).get("seams", [])
        check("graph: cross-root seam resolves to `lab:src/world.cpp`",
              any(s.get("target_id") == "lab:src/world.cpp" for s in seams), seams)
        check("graph: no unresolved refs", not g.get("unresolved"), g.get("unresolved"))
        rc, out, err = run(hq, "graph_from_cards.py", "--file", lab / "include" / "lab" / "vec.hpp")
        check("graph --file by absolute path of the 2nd root", rc == 0 and "lab:src/vec.cpp" in out, (rc, out[:800], err))
        rc, out, err = run(hq, "graph_from_cards.py")
        check("graph: tree view over both roots", rc == 0 and "lab" in out and "backends" in out, (rc, err))

        # --- validate + freshness: both roots, orphans of the 2nd root ----------------------------
        rc, out, err = run(hq, "validate_cards.py")
        check("validate: both roots (12 cards), clean", rc == 0 and "checked 12 cards, 0 with issues" in out
              and "lab:src/vec.cpp" in out, (rc, out[-1500:]))
        orphan = mp / "lab" / "src" / "gone.cpp.md"
        shutil.copy(mp / "lab" / "src" / "vec.cpp.md", orphan)
        rc, out, err = run(hq, "validate_cards.py")
        check("validate: orphan of the 2nd root found", rc == 1 and "lab:src/gone.cpp:" in out
              and "orphan" in out, out[-1200:])
        rc, out, err = run(hq, "check_cards_freshness.py")
        check("freshness: one block per root, orphan under root=lab",
              rc == 1 and "root=main" in out and "root=lab" in out
              and "src/gone.cpp.md" in out.split("root=lab", 1)[-1], out)
        main_block = out.split("root=lab", 1)[0]
        check("freshness: the default root does not see the 2nd root's cards", "gone.cpp" not in main_block
              and "lab/" not in main_block.split("ORPHAN")[-1] if "ORPHAN" in main_block else "gone.cpp" not in main_block,
              main_block)
        rc, out, err = run(hq, "validate_cards.py", "--project-root", "@")
        check("validate @: default root alone, without the 2nd root's cards", "gone.cpp" not in out
              and "lab/" not in out and "checked 8 cards" in out, out[-800:])
        rc, out, err = run(hq, "validate_cards.py", "--project-root", "@lab")
        check("validate @lab: the 2nd root alone", "src/gone.cpp" in out and "checked 5 cards" in out, out[-800:])
        rc, out, err = run(hq, "graph_from_cards.py", "--project-root", "@", "--json")
        check("graph @: default root alone", rc == 0 and not any(k.startswith("lab") for k in json.loads(out)["nodes"]),
              out[:300])
        orphan.unlink()

        # --- bundle, get_codeblock, find_code_usage, show_pyfile_api ---------------------------
        rc, out, err = run(hq, "collect_card_bundle.py", "lab:src/world.cpp")
        check("bundle: target in the 2nd root + its dep", rc == 0 and "TARGET: lab:src/world.cpp" in out
              and "DEP: lab:include/lab/world.hpp" in out, (rc, out[:500], err))
        rc, out, err = run(hq, "collect_card_bundle.py", lab / "src" / "vec.cpp")
        check("bundle: target by absolute path", rc == 0 and "TARGET: lab:src/vec.cpp" in out, (rc, err))

        rc, out, err = run(hq, "get_codeblock.py", "--file", lab / "src" / "vec.cpp", "--outline")
        check("get_codeblock: absolute path of the 2nd root", rc == 0 and "add" in out, (rc, out[:400], err))
        rc, out, err = run(hq, "get_codeblock.py", "--file", "src/world.cpp", "--outline")
        check("get_codeblock: relative path -> the 2nd root", rc == 0 and "void step" in out and not err,
              (rc, out[:400], err))
        rc, out, err = run(hq, "get_codeblock.py", "--file", "lab:src/world.cpp", "--outline")
        check("get_codeblock: `lab:path`", rc == 0 and "step" in out, (rc, err))
        (main_root / "src").mkdir()
        (main_root / "src" / "world.cpp").write_text("int main_side() { return 1; }\n", encoding="utf-8")
        rc, out, err = run(hq, "get_codeblock.py", "--file", "src/world.cpp", "--outline")
        check("get_codeblock: relative path in two roots -> default + warning",
              rc == 0 and "main_side" in out and "several roots" in err and "lab:src/world.cpp" in err, (rc, out[:300], err))
        rc, out, err = run(hq, "make_interface_card.py", "src/world.cpp")
        check("stamp: relative path in two roots -> warning too", "several roots" in err, err)
        shutil.rmtree(main_root / "src")

        rc, out, err = run(hq, "find_code_usage.py", "--file", lab / "include" / "lab" / "vec.hpp")
        check("find_code_usage: the file's own root is scanned", rc == 0 and "vec.cpp" in out and "world.hpp" in out,
              (rc, out[:800], err))
        rc, out, err = run(hq, "show_pyfile_api.py", "backends/_http.py")
        check("show_pyfile_api: relative path of the default root", rc == 0 and "_http" in out, (rc, err))

        # --- the stamp text does not depend on the root mode ------------------------------------
        old_style = tmp / "old_style"
        rc, out, err = run(hq, "make_interface_card.py", "src/vec.cpp", "--project-root", lab,
                           "--cards-dir", old_style)
        same = (old_style / "src/vec.cpp.md").read_text(encoding="utf-8") if rc == 0 else None
        check("2nd root card == the old explicit-flags card (--project-root <lab> --cards-dir D)",
              same is not None and same == (mp / "lab/src/vec.cpp.md").read_text(encoding="utf-8"), err)

        # --- backward compatibility: the same HQ with a one-root config ---------------------------
        fresh = tmp / "fresh.md"
        rc, out, err = run(hq, "make_interface_card.py", "backends/chat.py", "--out", fresh)
        before = fresh.read_text(encoding="utf-8")
        fresh.unlink()
        write_config(hq, main_root, lab, multi=False)
        rc, out, err = run(hq, "make_interface_card.py", "backends/chat.py", "--out", fresh)
        check("one root: the default root's card is stamped byte-identical",
              rc == 0 and fresh.read_text(encoding="utf-8") == before, err)
        rc, out, err = run(hq, "check_cards_freshness.py")
        check("one root: freshness prints the old single block", "root=" not in out
              and out.startswith("cards="), out[:300])
        rc, out, err = run(hq, "graph_from_cards.py", "--json")
        nodes1 = json.loads(out)["nodes"] if rc == 0 else {}
        check("one root: graph walks the whole map as before (ids are folder paths)",
              "lab/src/vec.cpp" in nodes1 and "lab:src/vec.cpp" not in nodes1, sorted(nodes1)[:8])

        # --- a contradiction in the config stops every tool with a clear message ------------------
        (hq / "tools" / "CONFIG__TOOLS.py").write_text(
            CONFIG.format(main=str(main_root), roots=f'PROJECT_ROOTS = {{"main": {str(lab)!r}}}'), encoding="utf-8")
        shutil.rmtree(hq / "tools" / "__pycache__", ignore_errors=True)
        rc, out, err = run(hq, "validate_cards.py")
        check("bad config: validate_cards stops with `Error: CONFIG__TOOLS:`", rc == 2
              and "Error: CONFIG__TOOLS:" in err and "disagree" in err, (rc, err))
        rc, out, err = run(hq, "get_codeblock.py", "--file", lab / "src" / "vec.cpp", "--outline")
        check("bad config: get_codeblock stops too", rc == 2 and "Error: CONFIG__TOOLS:" in err, (rc, err))
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("-" * 50)
    print(f"{len(FAILS)} failed" + (": " + ", ".join(FAILS) if FAILS else " (all checks passed)"))
    return 1 if FAILS else 0


if __name__ == "__main__":
    sys.exit(main())
