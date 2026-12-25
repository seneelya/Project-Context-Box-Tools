#!/usr/bin/env python3
"""Plan15 zone stamp: `make_interface_card --all` runs inside `find_code_usage.core.bulk_scope()`.
There one walk and one analysis per file serve every card. Checks:
- outside a scope nothing is remembered: a file added to the tree is seen by the next walk;
- inside a scope the walk is remembered (the tree is taken as unchanged), and leaving the
  scope forgets it;
- a `--all` zone run writes byte-identical cards to stamping each file on its own.
Synthetic temp trees only; the cache goes to a temp TOOLS_CACHE_DIR."""

import os
import subprocess
import sys
import tempfile

TOOLS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

from find_code_usage import core  # noqa: E402

MIC = os.path.join(TOOLS_DIR, "make_interface_card.py")

FILES = {
    "inc/vec.hpp": "#pragma once\nstruct Vec { float x, y; };\nfloat dot(const Vec& a, const Vec& b);\n"
                   "Vec add(const Vec& a, const Vec& b);\n",
    "inc/world.hpp": '#pragma once\n#include "vec.hpp"\nstruct World { Vec g; };\nvoid step(World& w);\n',
    "src/vec.cpp": '#include "../inc/vec.hpp"\nfloat dot(const Vec& a, const Vec& b) { return a.x*b.x + a.y*b.y; }\n'
                   "Vec add(const Vec& a, const Vec& b) { return {a.x+b.x, a.y+b.y}; }\n",
    "src/world.cpp": '#include "../inc/world.hpp"\nvoid step(World& w) { w.g = add(w.g, w.g); (void)dot(w.g, w.g); }\n',
    "tools/gen.cpp": '#include "../inc/world.hpp"\nint main() { World w{}; step(w); return 0; }\n',
}


def _tree(d):
    for rel, text in FILES.items():
        p = os.path.join(d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(text)


def _run(args, cache):
    env = {**os.environ, "TOOLS_CACHE_DIR": cache, "PYTHONIOENCODING": "utf-8"}
    r = subprocess.run([sys.executable, MIC, *args], capture_output=True, text=True,
                       encoding="utf-8", errors="replace", env=env)
    assert r.returncode == 0, r.stdout + r.stderr
    return r


def test_no_memo_outside_a_scope():
    with tempfile.TemporaryDirectory() as d:
        _tree(d)
        a = core.collect_files(d, {".cpp"})
        with open(os.path.join(d, "src", "extra.cpp"), "w", encoding="utf-8") as fh:
            fh.write("int extra() { return 1; }\n")
        b = core.collect_files(d, {".cpp"})
        assert len(b) == len(a) + 1, (a, b)


def test_memo_lives_only_inside_the_scope():
    with tempfile.TemporaryDirectory() as d:
        _tree(d)
        with core.bulk_scope():
            a = core.collect_files(d, {".cpp"})
            with open(os.path.join(d, "src", "extra.cpp"), "w", encoding="utf-8") as fh:
                fh.write("int extra() { return 1; }\n")
            inside = core.collect_files(d, {".cpp"})
            assert inside == a, "inside a scope the tree is taken as unchanged"
            assert core.bulk_memo() is not None
        assert core.bulk_memo() is None
        after = core.collect_files(d, {".cpp"})
        assert len(after) == len(a) + 1, (a, after)
        # a returned list is a copy: changing it does not change the memo
        with core.bulk_scope():
            x = core.collect_files(d, {".cpp"})
            x.clear()
            assert core.collect_files(d, {".cpp"}), "memo must not share the caller's list"


def test_zone_cards_equal_single_stamps():
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as cache, \
            tempfile.TemporaryDirectory() as zone, tempfile.TemporaryDirectory() as single:
        _tree(d)
        _run(["--all", "--language", "cpp", "--project-root", d, "--cards-dir", zone], cache)
        n = 0
        for rel in FILES:
            out = os.path.join(single, rel + ".md")
            os.makedirs(os.path.dirname(out), exist_ok=True)
            _run([rel, "--project-root", d, "--out", out], cache)
            with open(out, "rb") as fh:
                one = fh.read()
            with open(os.path.join(zone, rel + ".md"), "rb") as fh:
                many = fh.read()
            assert one == many, f"{rel}: zone card differs from the single stamp"
            n += 1
        assert n == len(FILES)


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    failed = 0
    for t in tests:
        try:
            t()
            print(f"ok   {t.__name__}")
        except AssertionError as e:
            failed += 1
            print(f"FAIL {t.__name__}: {e}")
    print(f"{len(tests) - failed}/{len(tests)} passed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
