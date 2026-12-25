#!/usr/bin/env python3
"""Plan15: `collect_files` walks with os.scandir and keeps a `Listing`. The listing answers
"is this a file?" and "mtime+size" without one disk call per path. Checks:
- the walk order and skips are the same as os.walk (blacklisted dir, symlink-free tree);
- every True/False the listing gives equals os.path.isfile; None means "ask the disk";
- stats equal os.stat; Tree / ScanCache give the same facts with and without the listing.
Synthetic temp trees only; the cache goes to a temp TOOLS_CACHE_DIR."""

import os
import sys
import tempfile

TOOLS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

from find_code_usage import core  # noqa: E402
from find_code_usage import cpp_includes  # noqa: E402

FILES = {
    "top.h": '#include "a/f.h"\n#include "nope.h"\n',
    "a/f.h": '#include "g.h"\n#include "b/z.h"\n#include "../top.h"\n',
    "a/g.h": "int g();\n",
    "a/b/k.cpp": '#include "../f.h"\n#include "intern/x.h"\n#include <vector>\n',
    "a/readme.txt": "not code\n",
    "node_modules/x/y.h": "int y();\n",
}
QUERIES = ["top.h", "a/f.h", "a/F.H", "a/b", "a", "a/f.h/z.h", "a/nope/z.h", "a/b/z.h",
           "a/readme.txt", "node_modules/x/y.h", "node_modules/q.h", "zz/q.h", "a/../top.h",
           "a/b/../../top.h", "TOP~1.H", "top.h:s", "../outside.h", "a\\f.h", "a/./f.h"]


def _tree(d):
    for rel, text in FILES.items():
        p = os.path.join(d, rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text)


def _old_collect(root, exts):
    """collect_files as it was before Plan15 (os.walk), for the order/skip comparison."""
    from pathlib import Path
    root_path = Path(root).resolve()
    out = []
    for dirpath, dirnames, filenames in os.walk(root_path):
        dirnames[:] = [x for x in dirnames if core.should_include_dir(x)]
        for fname in sorted(filenames):
            if any(fname.endswith(e) for e in exts):
                out.append(str(Path(dirpath) / fname))
    return out


def test_walk_same_as_os_walk():
    with tempfile.TemporaryDirectory() as d:
        _tree(d)
        exts = {".h", ".cpp", ".txt"}
        assert core.collect_files(d, exts) == _old_collect(d, exts)
        lst = core.Listing()
        assert core.collect_files(d, exts, listing=lst) == _old_collect(d, exts)
        assert not any("node_modules" in p for p in core.collect_files(d, exts))


def test_listing_answers_equal_disk():
    with tempfile.TemporaryDirectory() as d:
        _tree(d)
        lst = core.Listing()
        core.collect_files(d, {".h"}, listing=lst)
        answered = 0
        for q in QUERIES:
            p = os.path.join(d, q)
            r = lst.is_file(p)
            if r is not None:
                answered += 1
                assert r == os.path.isfile(p), f"{q}: listing {r}, disk {os.path.isfile(p)}"
        assert answered >= 12, answered
        # a skipped dir (node_modules) and outside the root -> the disk decides
        assert lst.is_file(os.path.join(d, "node_modules/x/y.h")) is None
        assert lst.is_file(os.path.join(d, "../outside.h")) is None
        assert lst.is_file(os.path.join(d, "TOP~1.H")) is None


def test_stats_equal_os_stat():
    with tempfile.TemporaryDirectory() as d:
        _tree(d)
        lst = core.Listing()
        files = core.collect_files(d, {".h", ".cpp"}, listing=lst)
        assert files and len(lst.stats) == len(files)
        for p in files:
            s = os.stat(p)
            assert lst.stats[os.path.normcase(os.path.abspath(p))] == (s.st_mtime_ns, s.st_size), p


def test_tree_facts_same_without_listing():
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as cache:
        _tree(d)
        old_env = os.environ.get("TOOLS_CACHE_DIR")
        os.environ["TOOLS_CACHE_DIR"] = cache
        try:
            fast = cpp_includes.Tree(d)
            a = fast.forward()
            slow = cpp_includes.Tree(d)
            slow.listing = core.Listing()   # empty listing -> every answer from the disk
            slow._fwd = None
            b = slow.forward()
            assert a == b, (a, b)
            # cached second run: same facts, all hits
            again = cpp_includes.Tree(d)
            assert again.forward() == a and again.cache_stats[1] == 0, again.cache_stats
        finally:
            if old_env is None:
                os.environ.pop("TOOLS_CACHE_DIR", None)
            else:
                os.environ["TOOLS_CACHE_DIR"] = old_env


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
