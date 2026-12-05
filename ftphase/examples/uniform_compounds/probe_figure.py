"""Figure of the `ti_side.py probe` step (Ni-Al GRACE-1L, B2): heating ramps from which the sweep window of the solid TI is read.
    python probe_figure.py -> out/nial_grace_1l/probe_window.png"""
import json, os
import numpy as np, pandas as pd
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
HERE = os.path.dirname(os.path.abspath(__file__)); O = os.path.join(HERE, "out", "nial_grace_1l")
wb = json.load(open(os.path.join(O, "ti_B2_B_rich_window.json"))); wa = json.load(open(os.path.join(O, "ti_B2_A_rich_window.json")))
fig, ax = plt.subplots(1, 3, figsize=(17, 4.8)); col = ["#1f77b4", "#ff7f0e", "#2ca02c"]
for c, (x, d) in zip(col, wb["detail"].items()):
    df = pd.read_csv(os.path.join(O, f"probe_B2_x{x}", "ramp.tsv"), sep="\t"); sm = df[["strain", "msd"]].rolling(50, center=True, min_periods=1).mean()
    ax[0].plot(df.T_set, 100 * sm.strain, color=c, label=f"x_Ni = {x}: B2 shape from " + (f"{d['T_structure']:.0f} K" if d["T_structure"] else "the start")); ax[1].semilogy(df.T_set, sm.msd.clip(lower=1e-3), color=c, label=f"x_Ni = {x}: melts at {d['T_instability']:.0f} K, cap {d['cap']:.0f} K")
    ax[1].axvline(d["cap"], color=c, ls=":", lw=1)
    if d["T_structure"]:
        ax[0].axvline(d["start"], color=c, ls=":", lw=1)
ax[0].axhline(3.0, color="0.4", ls="--", lw=0.8); ax[0].text(2550, 3.3, "3 %", ha="right", fontsize=8, color="0.3"); ax[0].set_ylabel("shape strain of the cell (%)"); ax[0].set_title("(a) Ni-rich side (Ni on Al sites): does the cell keep the B2 shape?\n(dotted: start of the sweep = last temperature above 3 % + 100 K)", fontsize=9)
ax[1].axhline(2.0, color="0.4", ls="--", lw=0.8); ax[1].text(350, 2.4, "2 Å$^2$", fontsize=8, color="0.3"); ax[1].set_ylabel("mean-squared displacement (Å$^2$)"); ax[1].set_title("(b) Ni-rich side: melting in the ramp\n(dotted: cap of the sweep = 0.75 x the melting temperature of the ramp)", fontsize=9)
for c, (x, d) in zip(col, wa["detail"].items()):
    t = np.array(d["jumped_atoms_by_T"]); ax[2].plot(t[:, 0], t[:, 1] / d["n_vacancies"], "o-", ms=3, color=c, label=f"x_Ni = {x} ({d['n_vacancies']} vacancies): jumps from {d['T_hop']:.0f} K, melts at {d['T_instability']:.0f} K")
    ax[2].axvline(d["T_hop"], color=c, ls=":", lw=1)
ax[2].set_ylim(0, 2.0); ax[2].set_ylabel("atoms that left their site / number of vacancies"); ax[2].set_title("(c) Al-rich side (Ni vacancies): when do atoms jump into vacant sites?\n(dotted: onset; the sweep must start at or below 0.8 x that)", fontsize=9)
for a in ax:
    a.set_xlabel("set temperature of the heating ramp (K)"); a.legend(fontsize=7.5, loc="upper left" if a is not ax[1] else "lower right")
fig.suptitle("Ni-Al, GRACE-1L, B2: heating ramps (NPT, flexible cell, about 400 atoms, 300 -> 2600 K in 120 ps) that fix the temperature window of the solid thermodynamic integration", fontsize=10)
fig.tight_layout(); fig.savefig(os.path.join(O, "probe_window.png"), dpi=130)
