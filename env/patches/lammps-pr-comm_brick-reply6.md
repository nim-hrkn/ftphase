<!-- FACT SHEET for a comment on lammps/lammps PR #5301 (state of 2026-12-15) - NOT a text to paste.
     LAMMPS .github/CODE_OF_CONDUCT.md ("Anonymous and AI-generated Interactions", added 2026-11-30): comments to maintainers are
     to be written by humans in their own words; AI-generated comments are to be avoided; context from an AI interaction may be
     included only if disclosed as such (a '>' quote or a clearly marked section with an explanatory comment above).
     So: the user writes the comment themselves and may use the facts below; if the test list is included as it stands, it
     goes in as a marked quote ("results collected by an AI tool").
     Facts: develop e6dfbdf57f merged into the PR branch, merge commit 8829acc05b pushed to
     nim-hrkn:fix-pair-comm-buffer-growth-develop on 2026-12-15; CI of 8829acc05b: all six workflows succeeded.
     Test outputs: env/lammps-cpu-mliap-dyn/{test/run_tests_merge.out,regress/run_regress_merge.out},
     env/lammps-gpu-mliap-dyn/test/{gpu_dyn.23430.out,routed_ms5M_v*.log},
     env/lammps-cpu-mliap-asan-dyn/test/asan_tests_merge.out (mygarden5).
     The English text below was written by Claude as a summary of these facts. -->

The branch had a conflict with develop after "KOKKOS ML-IAP: use the device pair communication for the feature exchange"
went in, so I merged the current develop (e6dfbdf57f) into it and pushed the merge commit.

The conflict was in `src/KOKKOS/pair_mliap_kokkos.cpp` only. I kept the new structure from develop (`device_route()`,
`exchange_pair_comm()`, the vector length checks and the fences) as it is. The only change on top of it is in the non-routed
branch of `exchange_pair_comm()`, which now calls `comm->forward_comm_dynamic(this,vec_len)` /
`comm->reverse_comm_dynamic(this,vec_len)` instead of `comm->forward_comm(this)` / `comm->reverse_comm(this)`. The two changes
do not overlap in purpose: the one in develop moves a device instance to the Kokkos device communication when the legacy path
would be used, this one grows the host buffers for the host path. The difference to develop is still 6 files, +98/-2.

Tests with the merged source (same set as before):

- exchange-only unified model, widths 4/32/128/256/300/704, brick and tiled, 1 and 4 MPI ranks (Kokkos Serial): all 24 run
  and give the same results as before the merge, and all 24 are clean under AddressSanitizer (rebuilt from the merged
  source); `examples/melt` (brick and tiled, 4 ranks) is clean under AddressSanitizer as well;
- MatterSim-5M (width 256) and NequIP-OAM-L (width 704) on the host path, 1 and 4 ranks, plain and under `hybrid/scaled` with
  `ufm`, brick and tiled: same energies as before;
- GPU device path, 1 rank (MatterSim, MACE, SevenNet, NequIP; plain, `hybrid/scaled`, tiled): energies equal to the build
  without the change; MatterSim with `pair/only on` (the routed branch from develop) gives the same energies as well;
- `examples/melt` (brick and tiled) and `examples/mliap/in.mliap.unified.lj.Ar`, 1 and 4 ranks, plain and with Kokkos: thermo
  output equal to the reference logs.

A note on the AddressSanitizer runs, in case someone repeats them: the binary is linked to the conda-forge OpenMPI 5, and it
only runs cleanly with two settings. Without `OMPI_MCA_memory=^patcher` it stops with "Illegal instruction" at startup, and
without `ASAN_OPTIONS=detect_leaks=0` LeakSanitizer reports leaks inside OpenMPI/PMIx at exit (exit code 1), also for
`lmp -h`. Neither comes from LAMMPS code. My build script ran its final `lmp -h` check without them and therefore returned an
error although the build had succeeded; the tests themselves always set both.

Not tested: more than one MPI rank on GPUs (I have a single GPU per node).

The CI runs of the merge commit all pass. The earlier runs of this branch were never started and expired after 30 days, which
is where the "Run failed" notifications came from.
