"""Free energies from molecular dynamics for the side of a compound on which the cells leave the parent structure at 0 K.

The uniform compound procedure (run_defects.py -> assemble.py, auto.py) relaxes every defect cell at 0 K and uses quasi-harmonic free
energies.  Where the relaxed cells leave the parent structure (run_defects.py check) the phase is not mechanically stable at 0 K and that
route gives only a lower bound of the range; if the phase exists there at temperature, its free energy has to come from molecular dynamics.
This script does that step for any registered system:

    python ti_side.py <system> <compound> <side> plan                 compositions, cells and sweeps that would be submitted (no AiiDA)
    python ti_side.py <system> <compound> <side> probe                heating ramps (NPT, flexible cell, ~400 atoms) at the first, middle and last
                                                                     composition: where the cell keeps the parent shape (start of the sweep)
                                                                     and where it melts (cap = 0.8 x that) -> ti_<compound>_<side>_window.json,
                                                                     used by plan / submit instead of a hand-made T_cap
    python ti_side.py <system> <compound> <side> submit [--configs 3] calphy solid TI (mode ts) of large cells with the constitutional
                                                                     defect of that side at random host sites; jobs alternate between
                                                                     the system's calphy codes; record out/<system>/ti_<compound>_<side>_jobs.json
    python ti_side.py <system> <compound> <side> status
    python ti_side.py <system> <compound> <side> assemble             mean over the arrangements, + configurational term (ideal mixing of the
                                                                     defects on the host sublattice) -> out/<system>/ti_<compound>.json, which
                                                                     assemble.py joins to the point-defect line of the compound
<side> = A_rich | B_rich.  Anti-sites and vacancies.  With vacancies the atoms next to a vacant site can jump into it; the Frenkel-Ladd step
ties every atom to its initial site, so the sweep has to start below the temperature at which the jumps begin (`probe` measures it; a
multi-vacancy B2 cell started at 1300 K lost atoms, at 1000 K it ran).  If the phase keeps its structure only above that temperature,
there is no window and `submit` refuses.

What is taken from the data, not chosen by hand: the kind of defect (defects_<compound>.json: constitutional_defects), the first
composition (the last multi-defect cells that kept the structure, so that the TI points overlap the point-defect line), the host sites.
What the system entry TI must give (it depends on the potential and the machine): the AiiDA WorkChain whose calphy settings and potential
are reused, the calphy codes, the start temperature of the sweep (above any low-temperature transformation of the phase) and the cap of the
sweep as a function of composition (below the solidus: a cell that melts during the sweep is lost).
First use: Ni-rich B2 with GRACE-1L (nial_eam/b2_nirich_ti.py; its 24 jobs can be read with `--record`).
"""
import argparse, json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE); sys.path.insert(0, os.path.join(HERE, "..", "aiida_txdiagram"))
KB = 8.617333262e-5

#: per system: WorkChain (name in mlip_solids_ti.RUNS or a pk), calphy codes, sweep start, sweep cap(x) as (x, T) points per compound and side
TI = {"nial_grace_1l": {"run": "nial_grace_1l", "codes": ("calphy@mygarden5", "calphy@mygarden6"), "T_lo": 1200.0,
                        "T_cap": {("B2", "B_rich"): [(0.56, 1750.0), (0.60, 1700.0), (0.62, 1650.0), (0.64, 1650.0), (0.66, 1620.0), (0.68, 1600.0), (0.72, 1600.0)]}}}
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
#: LAMMPS settings for `probe` (the same style / potential as the calphy jobs of the WorkChain); "T_cap" above is then not needed
TI["nial_grace_1l"]["lammps"] = {"exe": os.path.join(ROOT, "env/lammps-gpu-grace/bin/lmp_gpugrace"), "args": ["-k", "on", "g", "1", "-sf", "kk", "-pk", "kokkos", "newton", "on", "neigh", "half"],
                                 "pair_style": "grace/1l/kk/fp32", "pair_coeff": "* * " + os.path.join(ROOT, "potentials/grace/GRACE-1L-OMAT-medium-base-fp64-kokkos.npz") + " Al Ni",
                                 "masses": {"Al": 26.9815, "Ni": 58.6934}, "T_probe": (300.0, 2600.0)}
HOST_OF = {"B_on_A": 0, "A_on_B": 1, "Va_on_A": 0, "Va_on_B": 1}       # which element's sites carry the defect (0 = A, 1 = B)


def setup(system, name, side, force=False):
    """Everything that follows from the defect records: defect kind, host element, compositions, repeat of the cell."""
    import run_defects as rd
    cfg = rd.SYSTEMS[system](); c = cfg["compounds"][name]; A, B = cfg["elements"]; r = json.load(open(os.path.join(HERE, "out", system, f"defects_{name}.json"))); mu = r["multi"]
    dk = mu["constitutional_defects"][side]
    vac = dk.startswith("Va_")
    cells = [v for v in mu["cells"].values() if v["side"] == side and "dG_T_eV" in v]
    kept = [v["x"] for v in cells if not v.get("left_parent")]; gone = [v["x"] for v in cells if v.get("left_parent")]
    if not gone and not force:
        raise SystemExit(f"{name} {side}: no cell of this side left the parent structure (run `run_defects.py {system} check {name} ...` first); nothing to do")
    sgn = +1 if side == "B_rich" else -1; x_join = max(kept, key=lambda x: sgn * x); x_first_gone = min(gone, key=lambda x: sgn * x) if gone else float("nan")
    return {"cfg": cfg, "c": c, "A": A, "B": B, "x0": r["x0"], "site_counts": tuple(r["site_counts"]), "defect": dk, "vacancy": vac, "host": (A, B)[HOST_OF[dk]], "new": None if vac else (B, A)[HOST_OF[dk]], "sgn": sgn,
            "x_join": float(x_join), "x_first_gone": float(x_first_gone)}


def compositions(s, step=0.02, span=0.16, inside=1):
    """From ``inside`` steps before the join (overlap with the point-defect line) to ``span`` beyond it, on a grid of ``step``."""
    g = np.round(np.arange(0.0, 1.0 + 1e-9, step), 6); sgn = s["sgn"]; lo, hi = sorted((s["x_join"] - sgn * inside * step, s["x_join"] + sgn * span))
    xs = [float(x) for x in g if lo - 1e-9 <= x <= hi + 1e-9 and sgn * (x - s["x0"]) > 0]
    return sorted(xs)


def defect_fraction(s, x):
    """Defects per lattice SITE at composition ``x`` (fraction of B among the atoms).  Anti-site: |x - x0|.  Vacancy on A sites: the B atoms
    stay, x = x0 / (1 - c); on B sites: x = (x0 - c) / (1 - c)."""
    if not s["vacancy"]:
        return abs(x - s["x0"])
    return 1.0 - s["x0"] / x if s["host"] == s["A"] else (s["x0"] - x) / (1.0 - x)


def big_cell(s, system, name, x, seed, n_min=2000):
    """The relaxed compound cell repeated to at least ``n_min`` atoms with the constitutional defects of composition ``x`` at random host
    sites (anti-sites: the host atom is replaced; vacancies: it is removed)."""
    import run_defects as rd
    base = rd._setup(system, name)[3]; n = max(1, int(np.ceil((n_min / len(base)) ** (1 / 3) - 1e-9))); sc = base.repeat((n, n, n)); N = len(sc)
    host = [i for i, a in enumerate(sc) if a.symbol == s["host"]]; k = int(round(defect_fraction(s, x) * N))
    if not 0 < k <= len(host):
        raise SystemExit(f"x = {x}: needs {k} defects, {len(host)} host sites")
    pick = [int(i) for i in np.random.default_rng(seed).choice(host, k, replace=False)]
    if s["vacancy"]:
        del sc[sorted(pick)]
    else:
        for i in pick:
            sc[i].symbol = s["new"]
    return sc, k, len(host)


def s_conf(s, x):
    """Ideal mixing of the defects on the host sublattice, per ATOM (eV/K).  With vacancies the number of atoms per site is 1 - c."""
    na, nb = s["site_counts"]; f_host = (na if s["host"] == s["A"] else nb) / (na + nb); c = defect_fraction(s, x); y = c / f_host
    if not 0.0 < y < 1.0:
        return 0.0
    return -KB * f_host * (y * np.log(y) + (1 - y) * np.log(1 - y)) / ((1.0 - c) if s["vacancy"] else 1.0)


def probe_run(s, system, name, x, lm, out, n_min=400, steps=60000, dt=0.002, seed=11):
    """One heating ramp (NPT, fully flexible cell) of a random-defect cell of composition ``x`` from T_probe[0] to T_probe[1]; returns the
    thermo table (T, cell shape strain relative to the ideal cell at the same volume, mean-squared displacement)."""
    import subprocess
    import pandas as pd
    from ase.io import write
    at, k, nh = big_cell(s, system, name, x, seed, n_min=n_min); el = list(lm["masses"]); d = os.path.join(out, f"probe_{name}_x{x:.2f}"); os.makedirs(d, exist_ok=True)
    if os.path.exists(os.path.join(d, "ramp.tsv")) and (os.path.exists(os.path.join(d, "dump.probe")) or not s["vacancy"]):          # a finished ramp is reused (delete the folder to run it again)
        import pandas as pd
        return pd.read_csv(os.path.join(d, "ramp.tsv"), sep="\t"), len(at)
    write(os.path.join(d, "cell.data"), at, format="lammps-data", specorder=el, masses=False, atom_style="atomic", force_skew=True); T0, T1 = lm["T_probe"]
    inp = ["units metal", "boundary p p p", "atom_style atomic", "read_data cell.data"] + [f"mass {i + 1} {lm['masses'][e]}" for i, e in enumerate(el)] + [
        f"pair_style {lm['pair_style']}", f"pair_coeff {lm['pair_coeff']}", f"timestep {dt}", f"velocity all create {T0} {seed + 5} dist gaussian", "compute m all msd com yes",
        "thermo 100", "thermo_style custom step temp pe vol cella cellb cellc cellalpha cellbeta cellgamma c_m[4]", "thermo_modify flush yes",
        "dump d all custom 1000 dump.probe id xsu ysu zsu", "dump_modify d sort id",          # unwrapped scaled coordinates: which atoms have left their site (vacancy jumps)
        f"fix 1 all npt temp {T0} {T0} {100 * dt} tri 0.0 0.0 {1000 * dt}", "run 2000", "unfix 1", f"fix 1 all npt temp {T0} {T1} {100 * dt} tri 0.0 0.0 {1000 * dt}", f"run {steps}"]
    open(os.path.join(d, "in.probe"), "w").write("\n".join(inp) + "\n")
    subprocess.run([lm["exe"], *lm["args"], "-in", "in.probe", "-log", "log.probe"], cwd=d, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, check=False)
    rows, on = [], False
    for line in open(os.path.join(d, "log.probe")):
        w = line.split()
        if line.startswith("   Step") or (w[:1] == ["Step"]):
            on = True; continue
        if on and len(w) == 11:
            try:
                rows.append([float(v) for v in w])
            except ValueError:
                on = False
        elif on:
            on = False
    df = pd.DataFrame(rows, columns=["step", "T", "pe", "vol", "a", "b", "c", "alpha", "beta", "gamma", "msd"]); df = df[df.step > 2000].reset_index(drop=True)      # the ramp only
    from ase.cell import Cell
    h0 = at.cell[:]; strain = []
    for r in df.itertuples():
        h = Cell.fromcellpar([r.a, r.b, r.c, r.alpha, r.beta, r.gamma])[:]; q0 = Cell(h0).cellpar(); h0s = Cell.fromcellpar(q0)[:]            # both in the standard orientation
        F = np.linalg.solve(h0s, h).T; F = F / np.cbrt(np.linalg.det(F)); U = 0.5 * (F.T @ F - np.eye(3)); strain.append(float(np.abs(np.linalg.eigvalsh(U - np.trace(U) / 3 * np.eye(3))).max()))
    df["strain"] = strain; df["T_set"] = T0 + (T1 - T0) * (df.step - 2000) / steps; df.to_csv(os.path.join(d, "ramp.tsv"), sep="\t", index=False, float_format="%.6g")
    return df, len(at)


def probe_limits(df, strain_max=0.03, msd_melt=2.0, window=50, margin_lo=100.0, cap_factor=0.75):
    """Temperature window of a solid TI sweep from one heating ramp.

    T_instability = set temperature at which the smoothed mean-squared displacement passes ``msd_melt`` (A^2) for good: the crystal melts.
    A homogeneous periodic cell heated at ~20 K/ps overheats strongly (B2 NiAl with GRACE-1L: 2360 K in the ramp, melting point 1797 K,
    ratio 1.29-1.31; hand-made caps of 0.97 x the solidus ran without melting), so cap = ``cap_factor`` x T_instability, rounded down to 10 K.
    T_structure = highest set temperature below 0.9 T_instability at which the smoothed shape strain of the cell exceeds ``strain_max``:
    below it the cell is in another (sheared) structure.  The threshold is above the thermal shape fluctuation of a ~400-atom cell
    (about 1-2 %, growing towards melting).  start = T_structure + ``margin_lo`` (hysteresis of the reverse transformation on heating), or
    the first ramp temperature when the cell keeps its shape throughout.
    T_hop (cells with vacancies; None otherwise) is not found here: see `probe_hops`.
    Heuristic factors, calibrated on one case; a sweep that still melts or transforms shows up in calphy's check / the structure check and
    is rerun with a narrower window."""
    sm = df[["strain", "msd"]].rolling(window, center=True, min_periods=1).mean(); T = df.T_set.to_numpy(); above = sm.msd.to_numpy() > msd_melt
    i_m = next((i for i in range(len(T)) if above[i:].all()), None); T_inst = float(T[i_m]) if i_m is not None else None
    solid = T < 0.9 * (T_inst if T_inst is not None else T.max() / 0.9); st = sm.strain.to_numpy()[solid]; bad = np.where(st > strain_max)[0]
    T_struct = float(T[solid][bad[-1]]) if len(bad) else None
    return {"T_instability": T_inst, "cap": None if T_inst is None else float(np.floor(cap_factor * T_inst / 10) * 10), "T_structure": T_struct,
            "start": float(np.ceil(T[0] / 10) * 10) if T_struct is None else float(np.ceil((T_struct + margin_lo) / 10) * 10), "max_strain_solid": float(st.max()) if len(st) else None}


def probe_hops(d, T0, T1, steps, n_defects, d_nn, fraction=0.05):
    """Cells with vacancies: set temperature of the ramp at which atoms start to jump into the vacant sites.  From the dump of unwrapped
    scaled coordinates: an atom has jumped when it is more than 0.6 nearest-neighbour distances from where it started (drift of the centre
    of mass removed, cell taken as the average shape: scaled coordinates).  T_hop = first temperature from which at least
    max(2, ``fraction`` x number of vacancies) atoms have jumped.  The Frenkel-Ladd step of a solid TI ties every atom to its initial site,
    so the sweep has to START well below T_hop (a multi-vacancy B2 cell started at 1300 K lost atoms, at 1000 K it ran); the sweep itself
    may pass it.  Returns (T_hop or None, table of (T, atoms that jumped))."""
    frames, cur, cell = [], None, None
    with open(os.path.join(d, "dump.probe")) as f:
        lines = f.read().split("\n")
    i = 0
    while i < len(lines):
        if lines[i].startswith("ITEM: TIMESTEP"):
            step = int(lines[i + 1]); n = int(lines[i + 3]); box = lines[i + 4]; nb = 3
            h = np.array([[float(v) for v in lines[i + 5 + j].split()] for j in range(nb)])
            if "xy" in box:      # triclinic: xlo_bound xhi_bound xy / ylo_bound yhi_bound xz / zlo zhi yz
                xy, xz, yz = h[0, 2], h[1, 2], h[2, 2]; xlo = h[0, 0] - min(0, xy, xz, xy + xz); xhi = h[0, 1] - max(0, xy, xz, xy + xz); ylo = h[1, 0] - min(0, yz); yhi = h[1, 1] - max(0, yz)
                H = np.array([[xhi - xlo, 0, 0], [xy, yhi - ylo, 0], [xz, yz, h[2, 1] - h[2, 0]]])
            else:
                H = np.diag(h[:, 1] - h[:, 0])
            xs = np.array([[float(v) for v in lines[i + 9 + j].split()[1:4]] for j in range(n)]); frames.append((step, xs, H)); i += 9 + n
        else:
            i += 1
    frames = [fr for fr in frames if fr[0] >= 2000]
    if len(frames) < 3:
        return None, []
    x0 = frames[0][1]; need = max(2, int(np.ceil(fraction * n_defects))); tab = []
    for step, xs, H in frames:
        dsc = xs - x0; dsc -= dsc.mean(axis=0); dr = np.linalg.norm(dsc @ H, axis=1); tab.append((T0 + (T1 - T0) * (step - 2000) / steps, int((dr > 0.6 * d_nn).sum())))
    arr = np.array(tab); over = arr[:, 1] >= need; j = next((k for k in range(len(arr)) if over[k:].all()), None)
    return (None if j is None else float(arr[j, 0])), tab


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("system"); ap.add_argument("compound"); ap.add_argument("side", choices=["A_rich", "B_rich"]); ap.add_argument("cmd", choices=["plan", "probe", "submit", "status", "assemble"])
    ap.add_argument("--configs", type=int, default=3); ap.add_argument("--step", type=float, default=0.02); ap.add_argument("--span", type=float, default=0.16)
    ap.add_argument("--xs", default=None, help="compositions to use instead of the automatic grid, e.g. 0.44,0.46"); ap.add_argument("--force", action="store_true", help="plan / probe a side although no cell of it left the parent structure (tests)"); ap.add_argument("--record", default=None, help="assemble/status: another jobs.json (entries with pk, x; e.g. nial_eam/out_b2_nirich/jobs.json)")
    a = ap.parse_args(); out = os.path.join(HERE, "out", a.system); fj = a.record or os.path.join(out, f"ti_{a.compound}_{a.side}_jobs.json"); t = TI.get(a.system)
    s = setup(a.system, a.compound, a.side, force=a.force); xs = compositions(s, a.step, a.span) if a.xs is None else sorted(float(v) for v in a.xs.split(","))
    fp = os.path.join(out, f"ti_{a.compound}_{a.side}_window.json")
    if a.cmd == "probe":
        if t is None or "lammps" not in t:
            raise SystemExit(f"no LAMMPS settings for {a.system}: add TI['{a.system}']['lammps'] (exe, args, pair_style, pair_coeff, masses, T_probe)")
        px = sorted({xs[0], xs[len(xs) // 2], xs[-1]}); res = {"x": [], "start": [], "cap": [], "detail": {}}
        for x in px:
            df, n_at = probe_run(s, a.system, a.compound, x, t["lammps"], out); lim = probe_limits(df); lim["T_hop"] = None
            if s["vacancy"]:
                at_, k_, _ = big_cell(s, a.system, a.compound, x, 11, n_min=400); d_ = at_.get_all_distances(mic=True); lm_ = t["lammps"]
                lim["T_hop"], tab_ = probe_hops(os.path.join(out, f"probe_{a.compound}_x{x:.2f}"), lm_["T_probe"][0], lm_["T_probe"][1], 60000, k_, float(np.sort(d_[0])[1]))
                lim["jumped_atoms_by_T"] = [(round(T_), n_) for T_, n_ in tab_[::6]]; lim["n_vacancies"] = k_
                if lim["T_hop"] is not None:
                    lim["start_max"] = float(np.floor(0.8 * lim["T_hop"] / 10) * 10); lim["conflict"] = bool(lim["start"] > lim["start_max"]); lim["start"] = min(lim["start"], lim["start_max"]) if not lim["conflict"] else lim["start"]
            res["x"].append(x); res["start"].append(lim["start"]); res["cap"].append(lim["cap"]); res["detail"][f"{x:.2f}"] = {**lim, "atoms": n_at}
            print(f"x = {x:.2f} ({n_at} atoms): structure kept above {lim['T_structure']} K -> start {lim['start']:.0f} K; melts in the ramp at {lim['T_instability']} K -> cap {lim['cap']} K; largest shape strain while solid {lim['max_strain_solid']:.3f}"
                  + ("" if not s["vacancy"] else f"; vacancy jumps from {lim['T_hop']} K -> the sweep must start at or below {lim.get('start_max')} K" + (" : CONFLICT with the structure (no window)" if lim.get("conflict") else "")), flush=True)
            json.dump(res, open(fp, "w"), indent=1)
        return
    win = json.load(open(fp)) if os.path.exists(fp) else None            # measured window (probe) takes precedence over a hand-made T_cap
    if win and t is not None and all(v is not None for v in win["cap"]):
        t = {**t, "T_cap": {**t.get("T_cap", {}), (a.compound, a.side): list(zip(win["x"], win["cap"]))}, "T_start": list(zip(win["x"], [min(v["start"], v.get("start_max", 1e9)) for v in win["detail"].values()]))}
    cap = None if t is None else t["T_cap"].get((a.compound, a.side))
    T_hi = (lambda x: float(np.interp(x, [p[0] for p in cap], [p[1] for p in cap]))) if cap else None
    # start of the sweep: measured per composition by `probe` (interpolated, rounded up to 10 K), else the system's T_lo
    T_lo = (lambda x: float(np.ceil(np.interp(x, [p[0] for p in t["T_start"]], [p[1] for p in t["T_start"]]) / 10) * 10)) if t and "T_start" in t else ((lambda x: t["T_lo"]) if t else None)
    MIN_SPAN = 100.0                                  # compositions whose window is narrower are left out: the phase does not exist there as this structure
    if T_hi and T_lo:
        dropped = [x for x in xs if T_hi(x) - T_lo(x) < MIN_SPAN]; xs = [x for x in xs if x not in dropped]
        if win and s["vacancy"]:        # vacancies: the start needed by the structure must not exceed the start allowed by the jumps (per composition)
            px_ = win["x"]; need_ = [v["start"] if v.get("conflict") else (v["T_structure"] + 100.0 if v.get("T_structure") else 0.0) for v in win["detail"].values()]; allow_ = [v.get("start_max", 1e9) for v in win["detail"].values()]
            clash = [x for x in xs if np.interp(x, px_, need_) > np.interp(x, px_, allow_)]; xs = [x for x in xs if x not in clash]
            if clash:
                print(f"no temperature window at {clash}: the cell keeps its structure only above the temperature at which the vacancies start to jump")
        if dropped:
            print(f"no temperature window (the cell keeps the structure only from {[round(T_lo(x)) for x in dropped]} K, cap {[round(T_hi(x)) for x in dropped]} K): compositions {dropped} left out")
    if a.cmd == "plan" or (a.cmd == "submit" and (t is None or cap is None)):
        print(f"{a.system} {a.compound} {a.side}: constitutional defect {s['defect']} ({s['new'] or 'vacancy'} on {s['host']} sites); the cells keep the structure up to x = {s['x_join']:.4f}, leave it from x = {s['x_first_gone']:.4f}")
        print("compositions:", xs, f"x {a.configs} arrangements = {len(xs) * a.configs} jobs")
        if t is None or cap is None:
            print(f"no TI entry for {a.system} / ({a.compound}, {a.side}): add the WorkChain, the calphy codes, T_lo and the sweep cap T_cap(x) to TI in ti_side.py"); return
        for x in xs:
            at, k, nh = big_cell(s, a.system, a.compound, x, 0); print(f"  x = {x:.2f}: {k} defects on {nh} host sites, {len(at)} atoms, sweep {T_lo(x):.0f} -> {T_hi(x):.0f} K")
        return
    from aiida import load_profile, orm
    load_profile("ftphase"); rec = json.load(open(fj)) if os.path.exists(fj) else {"jobs": {}}
    if a.cmd == "status":
        for k, j in sorted(rec["jobs"].items()):
            n = orm.load_node(j["pk"]); print(k, j["pk"], "x=%.4f" % j["x"], n.process_state.value, n.exit_status)
        return
    if a.cmd == "submit":
        import mlip_solids_ti as ms
        from aiida.engine import submit
        from aiida.plugins import CalculationFactory
        wc, kids, prep = ms._workchain(ms.RUNS[t["run"]] if isinstance(t["run"], str) else t["run"]); sp = wc.inputs.spec.get_dict(); extra = wc.inputs.calphy_extra.get_dict() if "calphy_extra" in wc.inputs else {}
        Calphy = CalculationFactory("ftphase.calphy")
        for c in range(a.configs):
            for n, x in enumerate(xs):
                key = f"{a.compound}_{a.side}_x{x:.2f}_c{c}"
                if key in rec["jobs"]:
                    continue
                seed = 20261202 + n + 1000 * c; at, k, nh = big_cell(s, a.system, a.compound, x, seed); xt = at.get_chemical_symbols().count(s["B"]) / len(at); sweep = [T_lo(x), T_hi(x)]
                params = {"name": f"sol_{key}", "folder_prefix": f"sol_{key}", "mode": "ts", "elements": sp["elements"], "masses": sp["masses"], "pair_style": sp["pair_style"], "pair_coeff": sp["pair_coeff"],
                          "temperature": sweep, "pressure": 0.0, "reference_phase": "solid", "n_equilibration_steps": 10000, "n_switching_steps": [10000, 10000], "n_iterations": 1}
                params.update(extra); code = t["codes"][(n + c) % len(t["codes"])]
                b = Calphy.get_builder(); b.code = orm.load_code(code); b.structure = orm.StructureData(ase=at); b.potential = wc.inputs.potential; b.parameters = orm.Dict(dict=params)
                b.metadata.options = wc.inputs.calphy_options.get_dict(); b.metadata.label = f"calphy solid ti {a.system} {key} x={xt:.4f} ({len(at)} atoms)"
                node = submit(b); rec["jobs"][key] = {"pk": node.pk, "x": xt, "k": k, "n_atoms": len(at), "T_sweep": sweep, "code": code, "seed": seed}; print(key, node.pk, sweep, code, flush=True)
                json.dump(rec, open(fj, "w"), indent=1)
        return
    # assemble
    import pandas as pd
    rows = []
    for k, j in sorted(rec["jobs"].items()):
        nd = orm.load_node(j["pk"])
        if not nd.is_finished_ok:
            print("left out (not finished ok):", k, nd.process_state.value, nd.exit_status); continue
        sw = nd.outputs.sweep; T = sw.get_array("temperature"); F = sw.get_array("free_energy"); o = np.argsort(T); rows.append((round(j["x"], 6), T[o], F[o]))
    xs_ = sorted({r[0] for r in rows}); Tlo = max(r[1].min() for r in rows); Thi = min(max(r[1].max() for r in rows if r[0] == x) for x in xs_); Ts = [float(v) for v in np.arange(np.ceil(Tlo / 20) * 20, Thi + 1e-6, 20.0)]
    G = np.array([[np.mean([np.interp(Tq, r[1], r[2]) for r in rows if r[0] == x]) - Tq * s_conf(s, x) for x in xs_] for Tq in Ts])
    sd = {f"{x:.2f}": float(np.mean([np.std([np.interp(Tq, r[1], r[2]) for r in rows if r[0] == x]) for Tq in Ts]) * 1000) for x in xs_ if sum(r[0] == x for r in rows) > 1}
    res = {"compound": a.compound, "side": a.side, "x": [float(x) for x in xs_], "T": Ts, "G_eV_per_atom": G.tolist(), "n_arrangements": {f"{x:.2f}": int(sum(r[0] == x for r in rows)) for x in xs_},
           "spread_between_arrangements_meV": sd, "source": f"ti_side.py {a.system} {a.compound} {a.side}: calphy ts solid, >= 2000-atom cells, random {s['defect']}, + ideal sublattice entropy; record {os.path.relpath(fj, HERE)}"}
    json.dump(res, open(os.path.join(out, f"ti_{a.compound}.json"), "w"), indent=1)
    print(f"wrote out/{a.system}/ti_{a.compound}.json: x = {xs_}, T = {Ts[0]:.0f}-{Ts[-1]:.0f} K, spread between arrangements (meV/atom): {sd}")


if __name__ == "__main__":
    main()
