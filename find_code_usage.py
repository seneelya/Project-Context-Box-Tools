#!/usr/bin/env python3
"""
find_code_usage — find what symbols from a target module are actually used outside it.

Usage:
    find_code_usage --file "_core/auth.py" [--module-names "alt1,alt2"] [--project-root "."] [--language python|typescript]

Output (plain text):
    src/api/client.py: [CONSTANT, db_connect] [lazy: foo.function] [fallback: bar]
"""

import argparse
import os
import re
import sys
from pathlib import Path
from typing import Dict, List, Set, Tuple

# ---------------------------------------------------------------------------
# Load shared config (optional) — cascade: CLI > CONFIG__TOOLS > hardcoded defaults
# ---------------------------------------------------------------------------
_TOOLS_DIR = Path(__file__).resolve().parent
if str(_TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(_TOOLS_DIR))

try:
    import CONFIG__TOOLS

    CFG_PROJECT_ROOT = getattr(CONFIG__TOOLS, "PROJECT_ROOT", None)
    CFG_LANGUAGE = getattr(CONFIG__TOOLS, "LANGUAGE", "python")
    CFG_TEST_DIRS = getattr(CONFIG__TOOLS, "TEST_DIRS", [])
except ImportError:
    print("Warning: CONFIG__TOOLS.py missing — using defaults.", file=sys.stderr)
    CFG_PROJECT_ROOT = None
    CFG_LANGUAGE = "python"
    CFG_TEST_DIRS = []



def main():
    # Minimal parser to detect --file/--module before full parsing (for auto-detect)
    mini = argparse.ArgumentParser(add_help=False)
    mini.add_argument("--file")
    mini.add_argument("--language")  # Also check if language is explicitly set
    
    known, _ = mini.parse_known_args()
    
    # Auto-detect language from file extension only if --file provided and no explicit --language
    auto_lang = None
    if known.file and not known.language:
        from find_code_usage.handlers import language_for_file
        auto_lang = language_for_file(known.file)

    parser = argparse.ArgumentParser(
        add_help=False,
        description="Find where symbols from a target module are imported or used across the project.",
        usage="%(prog)s --file PATH [--module-names N1,N2,...] [--language LNG] [--project-root ROOT] [--incoming] [--verbose] [--tests-only] [--symbol NAME]"
    )
    parser.add_argument("-h", "--help", action="help", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    parser.add_argument("--file", help="Path to target file (relative or absolute)")
    parser.add_argument("--module", help="Module name instead of file path")
    parser.add_argument(
        "--module-names",
        default="",
        help="Comma-separated additional names by which this module can be imported"
    )
    
    parser.add_argument(
        "--language",
        default=auto_lang or CFG_LANGUAGE,
        help=f"Language handler/resolver. Auto-detected from extension if omitted. Supported: python, typescript, csharp, cpp (default: {CFG_LANGUAGE})"
    )
    parser.add_argument(
        "--project-root",
        default=None,
        help="Root to scan for consumers/imports, and FIRST base for a RELATIVE --file (cwd second). "
             "Not given -> CONFIG__TOOLS.PROJECT_ROOT if set and existing, else cwd. '@' -> "
             "CONFIG__TOOLS.PROJECT_ROOT, explicitly. Literal path -> used as given. "
             f"(CONFIG__TOOLS.PROJECT_ROOT={CFG_PROJECT_ROOT or 'unset'})"
    )
    parser.add_argument(
        "--tests-only",
        action="store_true",
        help="Show usages only from files under TEST_DIRS (configured in CONFIG__TOOLS.py)"
    )
    parser.add_argument(
        "--incoming",
        action="store_true",
        help="Resolve target file's upstream dependencies (requires --file)"
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Per-symbol detail with usage line numbers and code block levels. Default mode: where each symbol is used across the project. With --incoming: where each imported symbol is used inside the target file."
    )
    parser.add_argument(
        "--symbol",
        default="",
        help="Comma-separated symbol name(s) to filter output to (post-filter, works in every mode)"
    )
    args = parser.parse_args()

    symbol_filter = {s.strip() for s in args.symbol.split(",") if s.strip()} or None

    # Resolve --project-root: not given -> CONFIG__TOOLS.PROJECT_ROOT if it exists, else cwd
    # (Vision08 §5: the agent often starts OUTSIDE the project); "@" -> config, explicitly;
    # literal -> as given.
    # REQ-025: several roots in the config -> the file picks its root (absolute: the root holding
    # it; `name:path`; relative: the default root first, then the others); `@name` names one.
    test_dirs = CFG_TEST_DIRS
    try:
        import project_roots
        roots = project_roots.load()
    except ImportError:
        roots = None
    picked = None
    if roots is not None and args.project_root and args.project_root.startswith("@") and args.project_root != "@":
        picked = roots.by_name(args.project_root[1:])
        if picked is None:
            print(f"Error: --project-root {args.project_root}: no such root in CONFIG__TOOLS "
                  f"(known: {', '.join(roots.names()) or 'none'}).", file=sys.stderr)
            sys.exit(1)
    elif roots is not None and roots.multi and args.project_root is None and args.file:
        picked, abs_file = project_roots.locate(roots, args.file)
        if picked is not None:
            args.file = str(abs_file)
    if picked is not None:
        project_root = str(picked.path)
        test_dirs = getattr(roots.settings(picked, CONFIG__TOOLS), "TEST_DIRS", CFG_TEST_DIRS)
        project_roots.activate(picked)
    elif args.project_root is None:
        cfg_abs = os.path.abspath(CFG_PROJECT_ROOT) if CFG_PROJECT_ROOT else None
        if roots is not None and roots.default is not None and not CFG_PROJECT_ROOT:
            cfg_abs = str(roots.default.path)          # only PROJECT_ROOTS["main"] in the config
        project_root = cfg_abs if cfg_abs and os.path.isdir(cfg_abs) else os.path.abspath(".")
    elif args.project_root == "@":
        if not CFG_PROJECT_ROOT:
            print("Error: --project-root @ requires CONFIG__TOOLS.PROJECT_ROOT, but it isn't set.", file=sys.stderr)
            sys.exit(1)
        project_root = os.path.abspath(CFG_PROJECT_ROOT)
    else:
        project_root = os.path.abspath(args.project_root)
    if not os.path.isdir(project_root):
        print(f"Error: --project-root is not a directory: {project_root}", file=sys.stderr)
        sys.exit(1)

    if not args.file and not args.module:
        print("Find where symbols from a target module are imported or used across the project.")
        print("Usage: find_code_usage.py --file PATH [--module-names N1,N2,...] [--language LNG] [--incoming|--verbose|--tests-only] [--symbol NAME]")
        print(f"--project-root not given -> CONFIG__TOOLS.PROJECT_ROOT if set, else cwd (now: \"{project_root}\")")
        print()
        print("Full help with --help")
        sys.exit(1)

    # Relative --file (Vision08 §5): first under project_root, then cwd; turned absolute here so
    # everything below sees one unambiguous path. A hit in BOTH (different files) -> root wins +
    # a one-line warning (the REQ-002-A risk: a coincidental file under the root outranking the
    # one meant relative to cwd).
    if args.file and not os.path.isabs(args.file):
        under_root = os.path.abspath(os.path.join(project_root, args.file))
        under_cwd = os.path.abspath(args.file)
        if os.path.isfile(under_root):
            if os.path.isfile(under_cwd) and not os.path.samefile(under_root, under_cwd):
                print(f"Warning: '{args.file}' exists both under the project root and under cwd — "
                      f"using {under_root}; pass an absolute path for the other one.", file=sys.stderr)
            args.file = under_root
        elif os.path.isfile(under_cwd):
            args.file = under_cwd

    sys.path.insert(0, str(_TOOLS_DIR))
    from find_code_usage.core import resolve_target_names, scan_downstream, scan_incoming
    from find_code_usage.handlers import get_handler
    from find_code_usage import report

    try:
        target_path, target_names = resolve_target_names(args.file, args.module, args.module_names, project_root)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    # Validate --file if provided (required for --incoming mode). A relative --file was already
    # resolved to an absolute path above (root first, then cwd); the join below only matters
    # when neither existed, to print where it was looked for.
    target_path_abs = ""
    if args.file:
        file_arg = args.file if os.path.isabs(args.file) else os.path.join(project_root, args.file)
        target_path_abs = os.path.abspath(file_arg)
        if not os.path.isfile(target_path_abs):
            print(f"Error: --file does not exist or is not a file: {target_path_abs}", file=sys.stderr)
            sys.exit(1)
    elif args.incoming:
        print("Error: --incoming requires --file to be specified", file=sys.stderr)
        sys.exit(1)

    # ----- Incoming mode: what the target imports (upstream) -----
    if args.incoming:
        from find_code_usage.resolvers import get_resolver
        try:
            resolver = get_resolver(args.language)
        except ValueError as e:
            print(f"Error: {e}", file=sys.stderr)
            sys.exit(1)

        handler = None
        if args.verbose:
            try:
                handler = get_handler(args.language)
            except ValueError:
                handler = None

        resolved, externals, usages, stats = scan_incoming(
            resolver, target_path_abs, project_root, handler=handler, verbose=args.verbose
        )
        report.format_incoming(
            resolved, externals, usages, stats, project_root, target_path_abs,
            verbose=args.verbose, symbol_filter=symbol_filter,
        )
        return

    # ----- Default mode: who consumes the target's symbols (downstream) -----
    try:
        handler = get_handler(args.language)
    except ValueError as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)

    # For C#, the target's own namespace(s) are additional target names.
    if args.language.lower() in {"csharp", "cs"} and hasattr(handler, "_extract_namespace"):
        ns = handler._extract_namespace(target_path_abs)
        if ns:
            target_names.add(ns)
            parts = ns.split(".")
            for i in range(1, len(parts)):
                target_names.add(".".join(parts[:i]))

    data, dynamic = scan_downstream(
        project_root, handler, target_names, target_path_abs, args.language,
        bool(args.file), test_dirs, args.tests_only,
    )
    report.format_downstream(
        data, dynamic, project_root, verbose=args.verbose, symbol_filter=symbol_filter,
    )


if __name__ == "__main__":
    main()
