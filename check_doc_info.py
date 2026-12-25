"""check_doc_info: find markdown files whose sections lack their summary callouts.

The rule (Guide__Doc, Guide__Outline): a section opens with a typed callout `> [!info] ...` that
`get_codeblock --outline` shows after the title. Not every section needs one, so the check is by
share: inside every heading block (and the file itself), at least MIN_SHARE of its direct child
sections must carry a callout in their own body (anywhere before the next heading, as
get_codeblock finds it). A file that breaks the rule anywhere is reported:
"Looks like this file has problems with its summaries".

Usage:
    python check_doc_info.py <file.md | dir> [...]     # dirs: every *.md below them
    python check_doc_info.py docs --all                 # also list the files that pass
    python check_doc_info.py __HQ                       # minus CONFIG__TOOLS.DOC_SKIP (--no-skip: all)

Exit code: 0 all files pass, 1 a file has problems, 2 bad arguments.
"""
import argparse
import fnmatch
import os
import re
import sys
from pathlib import Path

# The hardcoded rule; which folders to leave out is the project's: CONFIG__TOOLS.DOC_SKIP.
MIN_SHARE = 0.5            # at least this share of a block's children carry a callout
FILE_GLOB = '*.md'         # what a directory argument expands to (recursively)
HQ = Path(__file__).resolve().parent.parent

HEADING = re.compile(r'^(#{1,6})\s+(.*?)\s*#*\s*$')
FENCE = re.compile(r'^\s*(```|~~~)')
CALLOUT = re.compile(r'^\s*>\s*\[![A-Za-z][\w-]*\]')


class Node:
    def __init__(self, level, title, line):
        self.level, self.title, self.line = level, title, line
        self.info = False
        self.kids = []


def parse(text):
    """The heading tree of a markdown text; a node's `info` is a callout in its own body."""
    root = Node(0, '(file)', 0)
    stack = [root]
    fence = None
    for n, line in enumerate(text.splitlines(), 1):
        m = FENCE.match(line)
        if m:
            fence = None if fence == m.group(1) else (fence or m.group(1))
            continue
        if fence:
            continue
        h = HEADING.match(line)
        if h:
            node = Node(len(h.group(1)), h.group(2), n)
            while stack[-1].level >= node.level:
                stack.pop()
            stack[-1].kids.append(node)
            stack.append(node)
        elif CALLOUT.match(line):
            stack[-1].info = True
    return root


def problems(root):
    """(line, title, with_info, kids) of every block whose children fall below MIN_SHARE."""
    out = []

    def walk(node):
        if node.kids:
            have = sum(k.info for k in node.kids)
            if have < MIN_SHARE * len(node.kids):
                out.append((node.line, node.title, have, len(node.kids)))
        for k in node.kids:
            walk(k)

    walk(root)
    return out


def config_skip():
    """CONFIG__TOOLS.DOC_SKIP: paths/globs relative to the HQ; no config or no key -> nothing skipped."""
    sys.path.insert(0, str(HQ / 'tools'))
    try:
        import CONFIG__TOOLS as cfg
        return [s.strip('/') for s in getattr(cfg, 'DOC_SKIP', [])]
    except Exception:
        return []


def skipped(path, skip):
    """The DOC_SKIP entry that covers `path` (itself or a folder above it), or None."""
    try:
        parts = path.resolve().relative_to(HQ).parts
    except ValueError:                                    # outside the HQ: the list does not apply
        return None
    for i in range(1, len(parts) + 1):
        for s in skip:
            if fnmatch.fnmatchcase('/'.join(parts[:i]), s) and s.count('/') == i - 1:
                return s
    return None


def files_of(args, skip=()):
    """Files as given + every *.md below the folders, minus `skip`. What is named directly always
    counts: a skipped file, or a folder inside a skipped one, is checked when asked for by name."""
    for a in args:
        p = Path(a)
        if p.is_dir():
            use = () if skipped(p, skip) else skip
            for dp, dn, fn in os.walk(p):
                dn[:] = sorted(d for d in dn if not skipped(Path(dp) / d, use))
                yield from (Path(dp) / f for f in sorted(fn)
                            if fnmatch.fnmatch(f, FILE_GLOB) and not skipped(Path(dp) / f, use))
        elif p.is_file():
            yield p
        else:
            print(f'not found: {a}', file=sys.stderr)
            sys.exit(2)


def main():
    # A Windows console / pipe is cp1252 or cp1251: a heading in Cyrillic or a `—` crashed print with
    # UnicodeEncodeError. utf-8 + replace, as in the other tools: never fail on output.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding='utf-8', errors='replace')
        except Exception:
            pass
    ap = argparse.ArgumentParser(
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description='Find markdown files whose sections lack their summary callouts (> [!info] ...).',
        epilog='''the rule (MIN_SHARE 0.5 in the header):
  inside every heading block, and the file's top level, at least half of the direct child
  sections carry a typed callout:   > [!info] <the main fact of the section>
  any type counts (info, note, summary ...), anywhere in the section's own body before the
  next heading; a plain "> quote" does not; code blocks are skipped.
  Not every section needs one, so the check is by share, not per section.

why: get_codeblock --outline shows the callout after the title, so the outline reads as an
  annotated table of contents (Guide__Doc, Guide__Outline).

skipped: CONFIG__TOOLS.DOC_SKIP (paths/globs from the HQ) when a FOLDER is expanded; a file or
  folder named directly is always checked; --no-skip turns the list off.

exit: 0 all files pass, 1 a file has problems, 2 a path not found.
more: check_doc_info__TLDR.md''')
    ap.add_argument('paths', nargs='+', help='markdown files or directories')
    ap.add_argument('--all', action='store_true', help='also list the files that pass')
    ap.add_argument('--no-skip', action='store_true', help='ignore CONFIG__TOOLS.DOC_SKIP')
    a = ap.parse_args()
    bad = 0
    for f in files_of(a.paths, () if a.no_skip else config_skip()):
        found = problems(parse(f.read_text(encoding='utf-8', errors='replace')))
        if not found:
            if a.all:
                print(f'OK   {f}')
            continue
        bad += 1
        print(f'BAD  {f}: looks like this file has problems with its summaries')
        for line, title, have, kids in found:
            where = f'L{line} {title}' if line else '(the file top level)'
            print(f'       {where}: {have} of {kids} child sections have a callout')
    if bad:
        print(f'{bad} file(s): add `> [!info] <the main fact>` under the headings (Guide__Doc, Guide__Outline).')
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
