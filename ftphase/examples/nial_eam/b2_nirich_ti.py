"""Ni-rich B2 with GRACE-1L by solid thermodynamic integration (calphy ts, 2000-atom cells with random Ni anti-sites).

Why: beyond x_Ni ~ 0.60 the relaxed B2 cell shears at 0 K (martensite-like; uniform_compounds/run_defects.py check), so the 0 K
relaxation + quasi-harmonic route cannot give the free energy of the high-temperature B2 there; molecular dynamics at temperature can.
    python b2_nirich_ti.py submit [--dry]      10x10x10 B2 (2000 atoms), Ni on a random set of Al sites, x = 0.56 ... 0.72; ts from 1200 K to a cap below the solidus;
                                              jobs alternate between the two GPU hosts; records out_b2_nirich/jobs.json
    python b2_nirich_ti.py status
    python b2_nirich_ti.py assemble            B2 rows with x > 0.55 of the GRACE-1L table (aiida_txdiagram/out/nial_grace_1l_b2l12ext_merged) replaced by
                                              the new cells (TI free energy - T s_conf, ideal mixing of the Ni anti-sites on the Al sublattice), hull
                                              at 1200-1600 K -> out_b2_nirich/ (07_two_phase_regions.tsv, b2_range.tsv, comparison of old and new rows)
Uses the potential / calphy settings of the GRACE-1L Ni-Al WorkChain (aiida_txdiagram/mlip_solids_ti.py RUNS["nial_grace_1l"]).
"""
import argparse, json, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "out_b2_nirich"); sys.path.insert(0, os.path.join(HERE, "..", "aiida_txdiagram"))
# T_HI: caps below the expected solidus of each composition (a cell that melts in the sweep is lost)
XS = (0.56, 0.60, 0.62, 0.64, 0.66, 0.68, 0.70, 0.72); T_LO = 1200.0; T_HI = {0.56: 1750.0, 0.60: 1700.0, 0.62: 1650.0, 0.64: 1650.0, 0.66: 1620.0, 0.68: 1600.0, 0.70: 1600.0, 0.72: 1600.0}; CODES = ("calphy@mygarden5", "calphy@mygarden6"); A0 = 2.88


def cell(x, seed):
    from ase import Atoms
    sc = Atoms("AlNi", scaled_positions=[(0, 0, 0), (0.5, 0.5, 0.5)], cell=[A0] * 3, pbc=True).repeat((10, 10, 10)); al = [i for i, a in enumerate(sc) if a.symbol == "Al"]
    k = int(round((x - 0.5) * len(sc))); rng = np.random.default_rng(seed)
    for i in rng.choice(al, k, replace=False):
        sc[int(i)].symbol = "Ni"
    return sc, k


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["submit", "status", "assemble"]); ap.add_argument("--dry", action="store_true"); ap.add_argument("--configs", type=int, default=1, help="random arrangements per composition (c0, c1, ...)"); a = ap.parse_args()
    from aiida import load_profile, orm
    load_profile("ftphase"); os.makedirs(OUT, exist_ok=True); fj = os.path.join(OUT, "jobs.json"); rec = json.load(open(fj)) if os.path.exists(fj) else {"jobs": {}}
    if a.cmd == "assemble":
        import pandas as pd
        from ftphase.records import FreeEnergyTable
        from ftphase.assemble import interpolate_T, builder_from_table
        from ftphase.diagram import scan, write_records
        KB = 8.617333262e-5; base = os.path.join(HERE, "..", "aiida_txdiagram", "out", "nial_grace_1l_b2l12ext_merged"); tab = FreeEnergyTable.from_tsv(os.path.join(base, "05_free_energies.tsv")); df = tab.df
        sconf = lambda x: 0.0 if x <= 0.5 else -KB * 0.5 * ((2 * x - 1) * np.log(2 * x - 1) + (2 - 2 * x) * np.log(2 - 2 * x))
        Ts = np.arange(1200.0, 1600.1, 20.0); rows = []; tmpl = df[(df.phase == "B2") & (df.x > 0.6)].iloc[0].to_dict()
        for k, j in sorted(rec["jobs"].items()):
            nd = orm.load_node(j["pk"])
            if not nd.is_finished_ok:
                print("not finished (left out):", k, nd.process_state.value, nd.exit_status); continue
            sw = nd.outputs.sweep; T = sw.get_array("temperature"); F = sw.get_array("free_energy"); o = np.argsort(T); T, F = T[o], F[o]
            for t in Ts[(Ts >= T.min() - 1e-6) & (Ts <= T.max() + 1e-6)]:
                r = dict(tmpl); r.update({"x": j["x"], "T": float(t), "G": float(np.interp(t, T, F) - t * sconf(j["x"])), "n_atoms": j["n_atoms"], "method": "calphy ts solid, 2000-atom cell with random Ni anti-sites (b2_nirich_ti.py)", "source": f"aiida pk {j['pk']}"}); rows.append(r)
        new = pd.DataFrame(rows); spread = new.groupby(["x", "T"]).G.agg(["std", "count"]).reset_index(); spread.to_csv(os.path.join(OUT, "spread_between_arrangements.tsv"), sep="\t", index=False, float_format="%.5f")
        print("arrangements per composition:", dict(new.groupby("x").source.nunique()), "| spread of G between arrangements (meV/atom, mean over T):", {round(x, 2): round(float(1000 * g["std"].mean()), 2) for x, g in spread[spread["count"] > 1].groupby("x")})
        new = new.groupby(["x", "T"], as_index=False).agg({**{c_: "first" for c_ in new.columns if c_ not in ("x", "T", "G")}, "G": "mean"}); old = df[(df.phase == "B2") & (df.x > 0.55)]
        # the same points in the form the uniform procedure reads (uniform_compounds/assemble.py: ti_<compound>.json), incl. the configurational term
        xs_ = sorted(new.x.unique()); Tc = [float(t) for t in Ts if all(np.isclose(new[np.isclose(new.x, x)]["T"], t).any() for x in xs_)]
        json.dump({"compound": "B2", "side": "B_rich", "x": [float(x) for x in xs_], "T": Tc, "G_eV_per_atom": [[float(new[np.isclose(new.x, x) & np.isclose(new["T"], t)].G.iloc[0]) for x in xs_] for t in Tc],
                   "n_arrangements": {f"{x:.2f}": int(spread[np.isclose(spread.x, x)]["count"].max()) for x in xs_}, "source": "nial_eam/b2_nirich_ti.py: calphy ts solid, 2000-atom cells, random Ni anti-sites, + ideal sublattice entropy"},
                  open(os.path.join(HERE, "..", "uniform_compounds", "out", "nial_grace_1l", "ti_B2.json"), "w"), indent=1)
        cmp_ = [{"T": t, "x_old": x, "G_old": float(np.interp(t, g["T"], g.G)), "G_new_interpolated": float(np.interp(x, *[v.to_numpy() for v in (new[np.isclose(new["T"], t)].sort_values("x").x, new[np.isclose(new["T"], t)].sort_values("x").G)]))}
                for t in (1300.0, 1500.0) for x, g in old.groupby("x") if new[np.isclose(new["T"], t)].x.min() <= x <= new[np.isclose(new["T"], t)].x.max()]
        cmp_ = pd.DataFrame(cmp_); cmp_["old_minus_new_meV"] = 1000 * (cmp_.G_old - cmp_.G_new_interpolated); cmp_.to_csv(os.path.join(OUT, "old_vs_new_rows.tsv"), sep="\t", index=False, float_format="%.5f"); print(cmp_.round(4).to_string(index=False))
        res = {}
        for label, d2 in (("old", df), ("new", pd.concat([df[~((df.phase == "B2") & (df.x > 0.55))], new], ignore_index=True))):
            ti = interpolate_T(FreeEnergyTable.from_dataframe(d2, tab.meta), Ts); build = builder_from_table(ti, fit="spline", fits={"fccAl": "poly", "fccNi": "poly", "liquid": "rk"}, poly_order=3, poly_orders={"liquid": 4, "fccAl": 2})
            reg = scan(build, Ts, min_width=0.002, gap_tol=2.5); reg = reg[reg.phase_a != reg.phase_b]; res[label] = reg
            if label == "new":
                write_records(os.path.join(OUT, "07_two_phase_regions.tsv"), reg, {"example": "Ni-Al GRACE-1L: B2 x > 0.55 from 2000-atom random-anti-site solid TI (b2_nirich_ti.py)"})
        out = []
        for t in Ts:
            row = {"T": float(t)}
            for label, reg in res.items():
                g = reg[np.isclose(reg["T"], t)]; xs = [r.x_a for r in g.itertuples() if r.phase_a == "B2"] + [r.x_b for r in g.itertuples() if r.phase_b == "B2"]
                part = [(r.phase_b if r.phase_a == "B2" else r.phase_a) for r in g.itertuples() if "B2" in (r.phase_a, r.phase_b) and max(r.x_a, r.x_b) > 0.55]
                row[f"B2_min_{label}"] = min(xs) if xs else np.nan; row[f"B2_max_{label}"] = max(xs) if xs else np.nan; row[f"Ni_side_partner_{label}"] = "+".join(sorted(set(part)))
            out.append(row)
        out = pd.DataFrame(out); out.to_csv(os.path.join(OUT, "b2_range.tsv"), sep="\t", index=False, float_format="%.4f"); print(out.round(3).to_string(index=False)); return
    if a.cmd == "status":
        for k, j in sorted(rec["jobs"].items()):
            n = orm.load_node(j["pk"]); print(k, j["pk"], "x=%.4f" % j["x"], n.process_state.value, n.exit_status, j["code"])
        return
    import mlip_solids_ti as ms
    from aiida.engine import submit
    from aiida.plugins import CalculationFactory
    wc, kids, prep = ms._workchain(ms.RUNS["nial_grace_1l"]); sp = wc.inputs.spec.get_dict(); extra = wc.inputs.calphy_extra.get_dict() if "calphy_extra" in wc.inputs else {}
    Calphy = CalculationFactory("ftphase.calphy")
    for n, (x, c) in enumerate((x, c) for c in range(a.configs) for x in XS):
        key = f"b2_x{x:.2f}_c{c}"; n = XS.index(x) + 1000 * c
        if key in rec["jobs"]:
            continue
        at, k = cell(x, 20261129 + n); T_SWEEP = [T_LO, T_HI[x]]; xt = at.get_chemical_symbols().count("Ni") / len(at)
        params = {"name": f"sol_{key}", "folder_prefix": f"sol_{key}", "mode": "ts", "elements": sp["elements"], "masses": sp["masses"], "pair_style": sp["pair_style"], "pair_coeff": sp["pair_coeff"],
                  "temperature": T_SWEEP, "pressure": 0.0, "reference_phase": "solid", "n_equilibration_steps": 10000, "n_switching_steps": [10000, 10000], "n_iterations": 1}
        params.update(extra); code = CODES[(XS.index(x) + c) % len(CODES)]
        print(key, "x=%.4f" % xt, k, "Ni anti-sites,", len(at), "atoms,", T_SWEEP, code, flush=True)
        if a.dry:
            continue
        b = Calphy.get_builder(); b.code = orm.load_code(code); b.structure = orm.StructureData(ase=at); b.potential = wc.inputs.potential; b.parameters = orm.Dict(dict=params)
        b.metadata.options = wc.inputs.calphy_options.get_dict(); b.metadata.label = f"calphy solid ti nial_grace_1l B2 Ni-rich random {key} x={xt:.4f} ({len(at)} atoms)"
        node = submit(b); rec["jobs"][key] = {"pk": node.pk, "x": xt, "k": k, "n_atoms": len(at), "T_sweep": T_SWEEP, "code": code, "seed": 20261129 + n}
        json.dump(rec, open(fj, "w"), indent=1)


if __name__ == "__main__":
    main()
