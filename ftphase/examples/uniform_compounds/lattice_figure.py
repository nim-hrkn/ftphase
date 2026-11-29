"""GRACE-FS Al-Li solids: compounds as declared in the input, against every compound replaced by the phase on its lattice (order or disorder
as the Monte Carlo finds it; assemble.py alli_grace_fs lattice=Al3Li:fcc,B32,Al2Li3,Al4Li9), with the ACE diagram of the uniform procedure.
    python lattice_figure.py -> out/alli_grace_fs/lattice_route.png"""
import os
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
import assemble
HERE = os.path.dirname(os.path.abspath(__file__)); c = assemble.CFG["alli_grace_fs"]
rd = lambda f: (lambda d: d[d.phase_a != d.phase_b])(pd.read_csv(f, sep="\t", comment="#"))
panels = [("(a) GRACE-FS: Al$_3$Li, Al$_2$Li$_3$, Al$_4$Li$_9$ as points,\nB32 as a range phase (declared in the input)", rd(c["reference"]), {"fcc": (0.08, 500), "B32": (0.50, 500), "bcc": (0.90, 500)}),
          ("(b) GRACE-FS: every compound replaced by the phase on its lattice\n(Al$_3$Li lattice = fcc; order or disorder from the Monte Carlo)", rd(os.path.join(HERE, "out", "alli_grace_fs", "uniform_two_phase_regions.tsv")), {"fcc\n(short-range\norder)": (0.12, 500), "B32\n(bcc-based,\nordered)": (0.53, 500), "bcc": (0.93, 600)}),
          ("(c) ACE: every compound by defect free energies\n(point-defect model; Fig. 18b)", rd(os.path.join(HERE, "..", "calphad_user_needs", "out", "8_uniform_two_phase_regions_extended.tsv")), {"fcc": (0.05, 500), "B32": (0.53, 640), "bcc": (0.95, 500)})]
pal = ["#d4b0d6", "#f4c08a", "#b0d8d0", "#e89ab5", "#9ec3e6", "#c9c9c9", "#a8cf8e", "#ffd27a", "#bc9ad0", "#f2a6a0", "#8fb8de", "#d8e6a0"]; COL = {}
fig, axes = plt.subplots(1, 3, figsize=(18, 6.6), sharey=True)
for ax, (title, r, lab) in zip(axes, panels):
    r = r[(r["T"] >= 299) & (r["T"] <= 701)]; dT = float(np.diff(np.sort(r["T"].unique())).min()); seen = {}
    for row in r.itertuples():
        k = "+".join(sorted((row.phase_a, row.phase_b))); col = COL.setdefault(k, pal[len(COL) % len(pal)])
        h = ax.fill_between([min(row.x_a, row.x_b), max(row.x_a, row.x_b)], row.T - dT / 2, row.T + dT / 2, color=col, lw=0); seen.setdefault(k, h)
    for t, (x, y) in lab.items():
        ax.text(x, y, t, ha="center", va="center", fontsize=9, color="0.15")
    if title.startswith("(b)"):
        ax.fill_between([0.67, 0.80], 290, 710, facecolor="none", edgecolor="0.3", hatch="///", lw=0.8)
        ax.text(0.99, 722, "hatched (0.67–0.80): the lattices of B32, Al$_2$Li$_3$, Al$_4$Li$_9$ differ by less\nthan the error of the expansions (3–7 meV/atom): not resolved", ha="right", va="bottom", fontsize=7.5)
        ax.axvline(0.398, color="0.3", ls=":", lw=1); ax.text(0.01, 722, "dotted line: end of the computed\nB32 lattice range (x = 0.40)", ha="left", va="bottom", fontsize=7.5, color="0.3")
    ax.set_title(title, fontsize=9.5); ax.set_xlabel("x_Li"); ax.set_xlim(0, 1); ax.set_ylim(290, 780); ax.legend(seen.values(), seen.keys(), fontsize=7.5, loc="upper center", bbox_to_anchor=(0.5, -0.11), ncol=3, title="two-phase fields", title_fontsize=7.5)
axes[0].set_ylabel("T (K)"); fig.tight_layout(); fig.savefig(os.path.join(HERE, "out", "alli_grace_fs", "lattice_route.png"), dpi=130)
