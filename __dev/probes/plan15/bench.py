"""bench.py N label=toolsdir:cachedir ... -- file : plain wall time per run, alternating."""
import os, subprocess, sys, time
n = int(sys.argv[1]); i = sys.argv.index("--")
variants = [a.split("=", 1) for a in sys.argv[2:i]]; target = sys.argv[i + 1]
B = r"Y:/AgentsWork/BlenderSources/blender-src-5.2.6"
res = {lab: [] for lab, _ in variants}
for k in range(n):
    for lab, spec in variants:
        tools, cache = spec.split("|")
        env = {**os.environ, "TOOLS_CACHE_DIR": cache}
        out = os.path.join(os.path.dirname(cache), f"bench_{lab}.md")
        t = time.perf_counter()
        r = subprocess.run([sys.executable, os.path.join(tools, "make_interface_card.py"), target,
                            "--project-root", B, "--out", out], capture_output=True, env=env, cwd=tools)
        res[lab].append(time.perf_counter() - t)
        assert r.returncode == 0, r.stderr[-500:]
for lab, v in res.items():
    print(lab, " ".join(f"{x:.1f}" for x in v), f"min {min(v):.2f}")
