"""Cells of 9_interaction_<name>.json whose sites could not be replayed (the stored static energy is not reproduced by the replayed
random choice: they come from an earlier call history) are recomputed with the present call sequence, so that every cell has known sites
and a structure check.   python redo_unverified.py <name>     (run after `defect_interaction_cells.py check <name>`)"""
import json, os, sys
import defect_interaction_cells as d
name = sys.argv[1]; f = os.path.join(d.OUT, f"9_interaction_{name}.json"); res = json.load(open(f))
bad = [k for k, v in res["cells"].items() if "strain_max" not in v]; print(name, "recomputing", len(bad), "cells:", " ".join(sorted(bad)), flush=True)
json.dump(res, open(f.replace(".json", "_before_redo.json"), "w"), indent=1)
for k in bad:
    del res["cells"][k]
json.dump(res, open(f, "w"), indent=1)
ks_main = sorted({int(k.split("_k")[1].split("_")[0]) for k in bad if int(k.split("_k")[1].split("_")[0]) <= 8}); ks_ext = sorted({int(k.split("_k")[1].split("_")[0]) for k in bad if int(k.split("_k")[1].split("_")[0]) > 8})
if ks_main:
    d.run(name, d.KS)
if ks_ext:
    d.run(name, (12, 16, 20))
d.check(name, calls=((d.KS, ("Al_on_Li", "Li_on_Al")),) if name == "Al3Li" else ((d.KS, ("Al_on_Li", "Li_on_Al")), ((12, 16, 20), ("Al_on_Li", "Li_on_Al"))))
