"""phases_zone.py <toolsdir> <make_interface_card args...> : function timers + per-card top list."""
import collections, functools, importlib, os, sys, time
tools = sys.argv[1]; args = sys.argv[2:]
sys.path.insert(0, tools); os.chdir(tools)
acc = collections.defaultdict(float); cnt = collections.Counter(); depth = collections.Counter()
per_card = []
def wrap(mod, owner, name, record=False):
    obj = getattr(owner, name)
    @functools.wraps(obj)
    def w(*a, **k):
        key = f"{mod}.{name}"
        depth[key] += 1; t = time.perf_counter()
        try: return obj(*a, **k)
        finally:
            depth[key] -= 1; dt = time.perf_counter() - t
            if depth[key] == 0: acc[key] += dt
            cnt[key] += 1
            if record: per_card.append((dt, str(a[1]) if len(a) > 1 else "?"))
    setattr(owner, name, w)
core = importlib.import_module("find_code_usage.core"); sc = importlib.import_module("find_code_usage.scan_cache")
ci = importlib.import_module("find_code_usage.cpp_includes"); cpp = importlib.import_module("stamp_langs.cpp")
ch = importlib.import_module("find_code_usage.handlers.cpp_handler")
mic = importlib.import_module("make_interface_card")
for m, o, n in [("core", core, "collect_files"), ("core", core, "scan_downstream"), ("core", core, "_read_text_cached"),
                ("ci", ci.Tree, "forward"), ("ci", ci.Tree, "reach"), ("ci", ci.Tree, "resolve"),
                ("cpp", cpp, "_header_decl_names"), ("cpp", cpp, "_decls"), ("cpp", cpp, "_analysis"),
                ("ch", ch.CppHandler, "analyze_file"), ("ch", ch.CppHandler, "wants_file"),
                ("mic", mic, "consumers_of"), ("mic", mic, "deps_of"), ("mic", mic, "_declared"),
                ("mic", mic, "_dep_for_importers"), ("mic", mic, "_stale_filter"), ("mic", mic, "_orphan_cards")]:
    wrap(m, o, n)
wrap("mic", mic, "build_card", record=True)
sys.argv = ["make_interface_card.py"] + args
t = time.perf_counter()
try: mic.main()
except SystemExit: pass
wall = time.perf_counter() - t
print(f"wall {wall:.2f}  cards {len(per_card)}", file=sys.stderr)
for k, v in sorted(acc.items(), key=lambda x: -x[1]):
    print(f"  {v:7.2f}s  x{cnt[k]:<8} {k}", file=sys.stderr)
print("slowest cards:", file=sys.stderr)
for dt, f in sorted(per_card, reverse=True)[:12]:
    print(f"  {dt:6.2f}s  {f}", file=sys.stderr)
