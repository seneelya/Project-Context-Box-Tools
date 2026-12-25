#!/usr/bin/env python3
"""Сборщик контекста: полная карточка цели + Public API её зависимостей — одним блоком.

Экономит ВЫЗОВЫ (action economy): вместо N чтений карточек агент делает один
вызов, а тул сам стягивает нужные карточки, режет из зависимостей только Public
API и склеивает. Толстый слой (API) тянется по требованию; тонкую топологию даёт
`graph_from_cards`.

Зависимости берутся из графа (`graph_from_cards.build_graph`) — колонка "From file".
`--depth N` разворачивает транзитивно (по умолчанию 1 — прямые зависимости).

Использование:
    python collect_card_bundle.py <file> [--cards-dir PATH] [--depth N]
Пример: python collect_card_bundle.py capture.py
Карточки: --cards-dir > CONFIG__TOOLS.MAP_DIR (от __HQ) > <project-root>/__map/.
"""

import argparse
import sys
from pathlib import Path

import CARD_FORMAT as cf
from graph_from_cards import build_graph, multi_roots, other_roots_cards, resolve_cards_dir, resolve_project_root  # соседний модуль в __HQ/tools/


def _find_card(cards_dir, target, skip=()):
    """target (root-relative id) -> (resolved_id, card_path) или (None, None).
    `skip` — card folders of other roots inside cards_dir (REQ-025)."""
    p = cards_dir / (target + ".md")
    if p.exists() and not any(s in p.parents for s in skip):
        return target, p
    base = target.split("/")[-1] + ".md"
    matches = [c for c in cards_dir.rglob("*.md") if "." in c.stem and c.name == base
               and not any(s == c.parent or s in c.parents for s in skip)]
    if len(matches) == 1:
        return matches[0].relative_to(cards_dir).as_posix()[:-3], matches[0]
    return None, None


def _find_card_roots(roots, target):
    """REQ-025: target = absolute path, `name:path` or a path/basename of some root -> (id, card).
    The root of an absolute / prefixed path is known; otherwise the default root first."""
    import os
    import project_roots
    r, rest = roots.split(target)
    if r is None and os.path.isabs(target):
        r = roots.for_path(target)
        rest = project_roots.rel_in(r, target) if r else target
    for root in ([r] if r else roots.all):
        tid, tpath = _find_card(root.cards_dir, rest, roots.skip_dirs(root))
        if tid is not None:
            return root.prefix + tid, tpath
    return None, None


def api_slice(text):
    """H1 (имя+сводка) + секция Public API из карточки; остальное отброшено."""
    lines = text.splitlines()
    out = []
    for line in lines:
        if line.startswith("# ") and not line.startswith("## "):
            out.append(line.rstrip())
            break
    in_api = False
    for line in lines:
        s = line.strip()
        if s.startswith("## "):
            in_api = cf.canon(s[3:].strip()) == "Public API"
            if in_api:
                out.append(line.rstrip())
            continue
        if in_api:
            out.append(line.rstrip())
    return "\n".join(out).strip()


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Bundle a file's card + its deps' Public API", add_help=False)
    ap.add_argument("-h", "--help", action="help", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    ap.add_argument("target", nargs="?", help="файл (root-relative), напр. capture.py или _engine/embed.py")
    ap.add_argument("--file", dest="file_opt", default=None, help="алиас позиционного target, то же самое")
    ap.add_argument("--project-root", type=str, default=None,
                     help="корень проекта. Не задан -> неявно CONFIG__TOOLS.PROJECT_ROOT своего "
                          "__HQ (должен существовать). '@' -> то же явно, без проверки. Литерал -> буквально.")
    ap.add_argument("--cards-dir", type=Path, default=None,
                    help="карточки. По умолч.: корень из конфига -> CONFIG__TOOLS.MAP_DIR (от __HQ), "
                         "нет ключа -> <root>/__map; явный --project-root -> <root>/__map")
    ap.add_argument("--depth", type=int, default=1, help="глубина транзитивных зависимостей (по умолч. 1)")
    args = ap.parse_args()

    target = args.file_opt if args.file_opt is not None else args.target
    if not target:
        ap.error("target file required (positional <target> or --file)")

    # REQ-025: several roots in the config and none named -> the target by its root, deps over all.
    roots = multi_roots(args.project_root, args.cards_dir)
    # Каталог карточек — общий резолвер card-тулов (Vision08); с явным --cards-dir корень не нужен.
    skip = ()
    if roots is not None:
        cards_dir = roots.default.cards_dir
    elif args.cards_dir and not str(args.project_root or "").startswith("@"):
        cards_dir = args.cards_dir.resolve()
    else:
        root = resolve_project_root(args.project_root)
        cards_dir = resolve_cards_dir(args.cards_dir, args.project_root, root)
        skip = other_roots_cards(root, cards_dir)
    if not cards_dir.exists():
        print(f"cards dir not found: {cards_dir}", file=sys.stderr)
        sys.exit(1)

    if roots is not None:
        tid, tpath = _find_card_roots(roots, target)
    else:
        tid, tpath = _find_card(cards_dir, target, skip)
    if tid is None:
        print(f"no card for '{target}' under {cards_dir}", file=sys.stderr)
        sys.exit(1)

    nodes = build_graph(cards_dir, roots=roots, skip=skip)["nodes"]

    # BFS по зависимостям до глубины depth (порядок обхода, без дублей и без цели)
    seen = set()
    order = []
    frontier = [tid]
    for _ in range(max(1, args.depth)):
        nxt = []
        for x in frontier:
            for d in nodes.get(x, {}).get("deps", []):
                if d != tid and d not in seen:
                    seen.add(d)
                    order.append(d)
                    nxt.append(d)
        frontier = nxt
        if not frontier:
            break

    print(f"# collect_card_bundle: {tid}  (depth={args.depth}, {len(order)} deps)")
    print()
    print(f"===== TARGET: {tid} =====")
    print(tpath.read_text(encoding="utf-8").strip())
    for d in order:
        dp = roots.card_of_id(d) if roots is not None else cards_dir / (d + ".md")
        print()
        print(f"===== DEP: {d} (Public API) =====")
        if dp.exists():
            sl = api_slice(dp.read_text(encoding="utf-8"))
            print(sl if sl else "(no Public API section)")
        else:
            print("(card missing)")


if __name__ == "__main__":
    main()
