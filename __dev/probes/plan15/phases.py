"""phases.py <toolsdir> <file> : inclusive wall time of key functions during one stamp (in-process)."""
import collections, functools, importlib, os, sys, time
tools, target = sys.argv[1], sys.argv[2]
sys.path.insert(0, tools); os.chdir(tools)
B = r"Y:/AgentsWork/BlenderSources/blender-src-5.2.6"
acc = collections.defaultdict(float); cnt = collections.Counter(); depth = collections.Counter()
def wrap(mod, owner, name):
    obj = getattr(owner, name)
    @functools.wraps(obj)
    def w(*a, **k):
        key = f"{mod}.{name}"
        depth[key] += 1; t = time.perf_counter()
        try: return obj(*a, **k)
        finally:
            depth[key] -= 1
            if depth[key] == 0: acc[key] += time.perf_counter() - t
            cnt[key] += 1
    setattr(owner, name, w)
core = importlib.import_module("find_code_usage.core"); sc = importlib.import_module("find_code_usage.scan_cache")
ci = importlib.import_module("find_code_usage.cpp_includes"); cpp = importlib.import_module("stamp_langs.cpp")
ch = importlib.import_module("find_code_usage.handlers.cpp_handler")
for m, o, n in [("core", core, "collect_files"), ("core", core, "scan_downstream"), ("core", core, "_read_text_cached"),
                ("sc", sc, "git_fingerprints"), ("sc", sc.ScanCache, "_load"), ("sc", sc.ScanCache, "fingerprint"), ("sc", sc.ScanCache, "save"),
                ("ci", ci.Tree, "forward"), ("ci", ci.Tree, "resolve"), ("ci", ci.Tree, "_exists"), ("ci", ci.Tree, "rel"), ("ci", ci, "scan_from_json"),
                ("ci", ci.Tree, "reverse"), ("ci", ci, "cpp_config"),
                ("cpp", cpp, "_header_decl_names"), ("cpp", cpp, "_decls"), ("ch", ch.CppHandler, "analyze_file")]:
    wrap(m, o, n)
# rebind module-level names imported by value elsewhere is not needed: callers use module attrs or Tree methods
mic = importlib.import_module("make_interface_card")
sys.argv = ["make_interface_card.py", target, "--project-root", B, "--out", os.path.join(os.environ["TOOLS_CACHE_DIR"], "..", "phase.md")]
t = time.perf_counter()
try: mic.main()
except SystemExit: pass
wall = time.perf_counter() - t
print(f"wall {wall:.2f}")
for k, v in sorted(acc.items(), key=lambda x: -x[1]):
    print(f"  {v:7.2f}s  x{cnt[k]:<7} {k}")
