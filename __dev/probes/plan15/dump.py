"""dump collect_files + forward for roots -> json. usage: dump.py out.json root..."""
import json, os, sys, time
sys.path.insert(0, r"T:/AgentsWork/ProjectStarter/__HQ/tools")
from find_code_usage import cpp_includes, core
from find_code_usage.glsl_tree import GlslTree
res = {}
for r in sys.argv[2:]:
    r = os.path.abspath(r)
    t = time.perf_counter()
    files = core.collect_files(r, cpp_includes.CPP_EXTS | {".py", ".glsl", ".frag", ".vert"})
    out = {"files": [os.path.relpath(p, r) for p in files]}
    for name, cls in (("cpp", cpp_includes.Tree), ("glsl", GlslTree)):
        try:
            tr = cls(r); f = tr.forward()
            out[name] = {tr.rel(k): [[tr.rel(a), c, l] for a, c, l in v] for k, v in f.items()}
        except Exception as e:
            out[name] = "ERR " + repr(e)
    res[r] = out
    print(f"{r}: {len(files)} files {time.perf_counter()-t:.2f}s", file=sys.stderr)
json.dump(res, open(sys.argv[1], "w"), sort_keys=True)
