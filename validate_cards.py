#!/usr/bin/env python3
"""Валидатор карточек по контракту `CARD_FORMAT.py`. Скупой вывод — коучит создателя.

Проверяет на карточку:
- H1 = имя файла (легаси `# name — summary` помечается как «перенеси сводку на отд. строку»);
- сводка (первая непустая строка после H1) не пуста (пустая строка после заголовка — ок);
- присутствуют ВСЕ секции из H2_SECTIONS (не-канонические/иноязычные заголовки помечаются как
  «мигрировать» через canon());
- `In-Project Dependencies` = `(none)` или таблица с колонками DEPS_COLUMNS; каждый `File Path`
  резолвится в существующую карточку (иначе — ошибка);
- `Public API` = `(none)` или ≥1 H3, или маркер `API: in source — …` (1.3.0: исходник существует,
  таблица семейств с колонками `FAMILIES_COLUMNS`); приватные `_x` в Public API запрещены (кроме `Re-exports`);
- (опц. с --project-root) сироты — карточка без исходника;
- `Runtime seams` (опционально, если есть) — `Kind`/`Shape` из закрытых словарей CARD_FORMAT;
  `Target`, похожий на путь проекта, резолвится тем же pending/unresolved, что File Path;
  свободный текст (URL/внешняя шина/бинарник) — не резолвится, не ошибка.

Отдельные НЕ-ошибочные статусы (exit не роняют): `pending` — dep на исходник без карточки;
`awaiting agent` — в карточке ещё остались директивы `<|fillN|>`, т.е. её надо пройти агентом.

Выход 1, если есть проблемы. Использование:
    python validate_cards.py [--cards-dir PATH] [--project-root PATH]
"""

import argparse
import sys
from pathlib import Path

import CARD_FORMAT as cf
from graph_from_cards import build_graph, card_files, multi_roots, other_roots_cards, resolve_cards_dir, resolve_project_root, _cells, _is_sep, _DASH


def _sections(lines):
    """-> [(raw_h2, [body_lines])] по порядку."""
    secs, cur = [], None
    for line in lines:
        if line.strip().startswith("## "):
            cur = [line.strip()[3:].strip(), []]
            secs.append(cur)
        elif cur is not None:
            cur[1].append(line)
    return secs


_PATHLIKE_EXTS = (".py", ".js", ".jsx", ".ts", ".tsx", ".cs", ".md", ".json", ".yaml", ".yml")


def _looks_pathlike(raw):
    """Эвристика для Runtime seams' Target (Plan03/Vision07): в отличие от `File Path`
    (контрактно ВСЕГДА путь проекта), Target может быть и свободным текстом (URL, имя внешней
    шины/бинарника) — pending/unresolved-проверку применяем, только если похоже на путь
    (есть '/' или известное расширение исходника) И это НЕ URL (схема 'scheme://' — http(s),
    postgres, redis, ... — никогда не путь проекта, даже если внутри есть '/'); иначе просто
    заметка, не ошибка."""
    tok = raw.split()[0] if raw.split() else raw
    if "://" in tok:
        return False
    return "/" in tok or "\\" in tok or tok.lower().endswith(_PATHLIKE_EXTS)


def _entry_name(h4_line):
    """'#### `\\_setup = x`' -> '_setup' (снимает бэктики, экранирование, звёздочки)."""
    e = h4_line.strip()[5:].strip().strip("`").strip()
    e = e.lstrip("\\").lstrip("*").lstrip("\\").strip()
    return e.split("(")[0].split("=")[0].split(" ")[0].strip()


def validate_card(path, cards_dir, unresolved_raw, project_root, seam_rows=None, ref_path=None):
    """`ref_path(raw)` -> the source a dependency/seam reference names (REQ-025: `name:path` is in
    another root); default `project_root / raw`, as before."""
    if ref_path is None:
        def ref_path(raw):
            return None if project_root is None else project_root / raw
    issues = []
    pending = []   # File Path -> исходник есть, карточки пока нет (норм при поштучной сборке)
    seam_rows = seam_rows or []   # [{target, target_id, symbol, kind, shape, why}, ...] из build_graph()
    summary = ""
    lines = path.read_text(encoding="utf-8").splitlines()
    fname = path.name[:-3]  # 'db.py'

    # H1 + сводка
    h1, idx = None, None
    for i, line in enumerate(lines):
        s = line.strip()
        if s.startswith("# ") and not s.startswith("## "):
            h1, idx = s[2:].strip(), i
            break
    if h1 is None:
        issues.append("no H1 `# <filename>`")
    else:
        legacy = bool(_DASH.search(h1))
        name = _DASH.split(h1, 1)[0].strip() if legacy else h1
        if name != fname:
            issues.append(f"H1 name '{name}' != file '{fname}'")
        if legacy:
            issues.append("legacy H1: move summary onto its own line below H1")
        summary = _DASH.split(h1, 1)[1].strip() if legacy else ""
        if not summary:
            for line in lines[idx + 1:]:
                t = line.strip()
                if not t:
                    continue
                if t.startswith("#"):
                    break
                if cf.for_importers_text(t) is not None:
                    continue          # `Why for importers:` is not the summary (Plan14)
                summary = t
                break
        if not summary:
            issues.append("empty summary (first non-empty line after H1)")
        # `Why for importers:` (Plan14) — optional, one line, with a value
        fi = []
        for line in lines[idx + 1:]:
            if line.strip().startswith("## "):
                break
            v = cf.for_importers_text(line)
            if v is not None:
                fi.append(v)
        if len(fi) > 1:
            issues.append(f"`{cf.FOR_IMPORTERS}` twice: keep one line")
        if any(not v or cf.is_agent_directive(v) for v in fi):
            issues.append(f"`{cf.FOR_IMPORTERS}` without a value: write the role or delete the line")

    # секции
    secs = _sections(lines)
    present = {}
    for raw, body in secs:
        c = cf.canon(raw)
        present.setdefault(c, (raw, body))
        if c in cf.H2_SECTIONS_PACKAGE and raw != c:
            issues.append(f"non-canonical header '{raw}' -> '{c}'")
    for sec in cf.sections_for(fname):
        if sec not in present:
            issues.append(f"missing section: {sec}")

    # In-Project Dependencies
    if "In-Project Dependencies" in present:
        body = present["In-Project Dependencies"][1]
        if not cf.is_empty("\n".join(body)):
            hdr = None
            for line in body:
                if line.strip().startswith("|"):
                    cells = _cells(line)
                    if _is_sep(cells):
                        continue
                    hdr = [cf.canon(c) for c in cells]
                    break
            if hdr is None:
                issues.append("In-Project Dependencies: neither (none) nor a table")
            elif hdr != cf.DEPS_COLUMNS:
                issues.append(f"deps columns {hdr} != {cf.DEPS_COLUMNS}")

    for raw in unresolved_raw:
        # Исходник существует, а карточки-цели ещё нет -> «в очереди», НЕ ошибка:
        # при поштучной сборке зависимость на не-скарженный сосед — норма, не повод
        # выкидывать реальную строку deps. Настоящая ошибка — когда и исходника нет.
        if ref_path(raw) is not None and ref_path(raw).exists():
            pending.append(raw)
        else:
            issues.append(f'File Path resolves to neither a card nor a source file: "{raw}"')

    # Runtime seams (опционально — Plan03/Vision07; секция НЕ в H2_SECTIONS, её отсутствие —
    # не issue). Kind/Shape — закрытые словари; Target — pending/unresolved ТОЛЬКО если похож
    # на путь проекта (см. _looks_pathlike) — свободный текст вне проекта не резолвится и не
    # считается ошибкой, это законная форма (внешний бинарник/шина/URL).
    for row in seam_rows:
        target = row["target"]
        if not cf.is_valid_seam_kind(row["kind"]):
            issues.append(f"Runtime seams: invalid Kind '{row['kind']}' (target \"{target}\")")
        if not cf.is_valid_seam_shape(row["shape"]):
            issues.append(f"Runtime seams: invalid Shape '{row['shape']}' (target \"{target}\")")
        if row.get("target_id") is None and _looks_pathlike(target):
            if ref_path(target) is not None and ref_path(target).exists():
                pending.append(target)
            else:
                issues.append(f'Runtime seams: Target resolves to neither a card nor a source file: "{target}"')

    # Public API — приватные вне Re-exports
    if "Public API" in present:
        body = present["Public API"][1]
        if not cf.is_empty("\n".join(body)):
            cur_h3, has_h3 = None, False
            for line in body:
                s = line.strip()
                if s.startswith("### "):
                    cur_h3, has_h3 = cf.canon(s[4:].strip()), True
                elif s.startswith("#### "):
                    nm = _entry_name(line)
                    if nm.startswith("_") and cur_h3 not in cf.PRIVATE_OK_SUBSECTIONS:
                        issues.append(f"review: private '{nm}' in Public API (keep only if consumed elsewhere)")
            # "API: in source" (CARD_FORMAT 1.3.0): signatures live in the named source — the
            # marker replaces H4 entries; the link must not lie, the family table has fixed columns.
            src = next((cf.api_in_source_file(ln) for ln in body if cf.api_in_source_file(ln)), None)
            if src:
                if project_root is not None and not (project_root / src).exists():
                    issues.append(f'Public API: "{cf.API_IN_SOURCE}" names a missing source: "{src}"')
                hdr = next((ln for ln in body if ln.strip().startswith("|")), None)
                cols = [c.strip() for c in hdr.strip().strip("|").split("|")] if hdr else []
                if cols != cf.FAMILIES_COLUMNS:
                    issues.append(f"Public API: family table columns must be {cf.FAMILIES_COLUMNS}")
            elif not has_h3:
                issues.append("Public API: neither (none) nor an H3 subsection")

    # сироты (опц.)
    if project_root is not None:
        node_id = path.relative_to(cards_dir).as_posix()[:-3]
        if not (project_root / node_id).exists():
            issues.append("orphan: source file missing — delete this card")

    # «ждёт агента» — незаполненные директивы `<|fillN|>`. НЕ ошибка: статус для
    # оркестратора/автора «эту карточку ещё надо пройти агентом». Перечисляем ГДЕ.
    awaiting = []
    if summary and cf.is_agent_directive(summary):
        awaiting.append("(summary)")
    for raw, body in secs:
        if any(cf.has_agent_directive(ln) for ln in body):
            sec = cf.canon(raw)
            if sec not in awaiting:
                awaiting.append(sec)

    return issues, pending, awaiting


def main():
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    ap = argparse.ArgumentParser(description="Validate cards against CARD_FORMAT.py", add_help=False)
    ap.add_argument("-h", "--help", action="help", default=argparse.SUPPRESS, help=argparse.SUPPRESS)
    ap.add_argument("--cards-dir", type=Path, default=None,
                    help="карточки. По умолч.: корень из конфига -> CONFIG__TOOLS.MAP_DIR (от __HQ), "
                         "нет ключа -> <root>/__map; явный --project-root -> <root>/__map")
    ap.add_argument("--project-root", type=str, default=None,
                    help="корень проекта (для сирот/pending). Не задан -> неявно "
                         "CONFIG__TOOLS.PROJECT_ROOT своего __HQ (должен существовать). '@' -> то же "
                         "явно, без проверки. Литерал -> буквально.")
    args = ap.parse_args()

    # REQ-025: several roots in the config and none named -> every root, each card against its own.
    roots = multi_roots(args.project_root, args.cards_dir)
    # Корень: заданный руками флаг ГЛАВНЕЕ конфига; иначе CONFIG__TOOLS.PROJECT_ROOT.
    project_root = resolve_project_root(args.project_root)
    # Каталог карточек — общий резолвер card-тулов (Vision08: --cards-dir > MAP_DIR > <root>/__map).
    cards_dir = roots.default.cards_dir if roots else resolve_cards_dir(args.cards_dir, args.project_root,
                                                                         project_root)
    if not cards_dir.exists():
        print(f"cards dir not found: {cards_dir}", file=sys.stderr)
        sys.exit(1)

    # рёбра/резолв берём из графа один раз (deps unresolved + Runtime seams, уже с target_id)
    skip = () if roots else other_roots_cards(project_root, cards_dir)
    graph = build_graph(cards_dir, roots=roots, skip=skip)
    unresolved_by_card = {}
    for nid, raw in graph["unresolved"]:
        unresolved_by_card.setdefault(nid, []).append(raw)

    # (card path, its id, its cards dir, its root path, reference -> source)
    if roots:
        work = []
        for r in roots.all:
            def ref_path(raw, _r=r):
                parts = raw.split()
                rr, rest = roots.resolve_ref((parts[0] if parts else raw).strip(), _r)
                return rr.path / rest
            for p in roots.iter_cards(r):
                if "." in p.stem:
                    work.append((p, r.prefix + p.relative_to(r.cards_dir).as_posix()[:-3],
                                 r.cards_dir, r.path, ref_path))
    else:
        work = [(p, p.relative_to(cards_dir).as_posix()[:-3], cards_dir, project_root, None)
                for p in card_files(cards_dir, skip) if "." in p.stem]
    total = len(work)
    bad = 0
    report = []
    pending_all = {}
    awaiting_all = {}
    for p, nid, cdir, root, ref_path in work:
        seam_rows = graph["nodes"].get(nid, {}).get("seams", [])
        issues, pending, awaiting = validate_card(
            p, cdir, unresolved_by_card.get(nid, []), root, seam_rows, ref_path)
        if issues:
            bad += 1
            report.append((nid, issues))
        if pending:
            pending_all[nid] = pending
        if awaiting:
            awaiting_all[nid] = awaiting

    for nid, issues in sorted(report):
        print(f"{nid}:")
        for iss in issues:
            print(f"  - {iss}")

    # «В очереди» — НЕ ошибка: зависимость на существующий исходник, чья карточка ещё не
    # создана. Печатаем как справку (не роняем exit), чтобы агент НЕ выкидывал реальные deps.
    if pending_all:
        n = sum(len(v) for v in pending_all.values())
        print(f"\npending ({n}) — deps на исходники без карточек (норм при сборке; не ошибка):")
        for nid, raws in sorted(pending_all.items()):
            print(f"  {nid}: {', '.join(raws)}")

    # «Ждёт агента» — НЕ ошибка: в карточке ещё остались директивы `<|fillN|>`, значит
    # её нужно пройти агентом (заполнить прозу). Печатаем статусом, exit не роняем.
    if awaiting_all:
        print(f"\nawaiting agent ({len(awaiting_all)}) — карточки с незаполненными "
              f"`<|fillN|>` (ждут прохода агента; не ошибка):")
        for nid, secs in sorted(awaiting_all.items()):
            print(f"  {nid}: {', '.join(secs)}")

    print(f"\nchecked {total} cards, {bad} with issues, {total - bad} clean"
          + (f", {len(pending_all)} with pending deps" if pending_all else "")
          + (f", {len(awaiting_all)} awaiting agent" if awaiting_all else ""))
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()
