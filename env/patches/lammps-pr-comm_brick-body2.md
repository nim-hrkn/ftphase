<!-- MATERIAL for editing the description of lammps/lammps PR #5301 (2026-12-15) - not a text to paste as it stands.
     LAMMPS .github/CODE_OF_CONDUCT.md (2026-11-30): the pull request body is to explain the changes in the author's own words.
     Mechanical edits against the body as posted (fine to apply): the draft header (title, "Body (paste ...)") and the trailing
     "How to open it" paragraph removed; checklist line "AI tools attribution is included" added.
     Written by Claude, to be rewritten by the user in their own words: the "Update" paragraph under Summary and the AI section
     (it lists what the AI tool did: all code changes incl. forward/reverse_comm_dynamic and the merge resolution, the
     description, the comment drafts, running builds and tests). The PR template's AI section is the only place for AI
     attribution (.github/copilot-instructions.md). -->

**Summary**

`CommBrick::forward_comm(Pair *)` and `CommBrick::reverse_comm(Pair *)` pack `nsize*sendnum` doubles into `buf_send` and receive
`nsize*recvnum` doubles into `buf_recv` without checking the buffer sizes. The buffers are sized in `borders()` from `maxforward`
and `maxreverse`, which `Comm::init()` reads from `pair->comm_forward` / `pair->comm_reverse` at init time. A pair style that only
knows its communication width when it communicates overflows the heap. `pair mliap/kk` is such a style: its `forward_exchange()` /
`reverse_exchange()` set `comm_forward` / `comm_reverse` to the feature width of the Python ML-IAP model (64-256 for current
message-passing models such as MACE, NequIP or MatterSim) and then call `comm->forward_comm(this)` / `reverse_comm(this)`.
On the device path (`CommKokkos::forward_comm_device`) the Kokkos buffers are resized per call, so GPU runs were correct; on the
host path (a KOKKOS build with the Serial or OpenMP backend, or `package kokkos comm host`) the same models crashed with
`malloc(): unaligned tcache chunk detected`, segmentation faults inside the model, or deadlocks.

This PR grows `buf_send` / `buf_recv` per swap when `nsize` times the swap count exceeds them, in both functions.

Update (2026-11-14, as discussed below): `forward_comm(Pair *)` / `reverse_comm(Pair *)` are unchanged from develop again.
The buffer growth is in two new methods, `forward_comm_dynamic(Pair *, int)` / `reverse_comm_dynamic(Pair *, int)` (declared in
`Comm`, implemented in `CommBrick` and `CommTiled`), which grow the buffers for the size of the call and then invoke the regular
methods; `pair mliap/kk` is the only caller. The paragraphs below describe the first version; the tests of the current version
are in the comments.

**Related Issue(s)**

None filed. Reproducer: a `MLIAPUnified` model that calls `data.forward_exchange(copy_from, copy_to, vec_len)` with
`vec_len >= 128` on a 108-atom cell (`-k on t 1 -sf kk`, 1 or 4 MPI ranks) crashes without the patch and runs with it;
`vec_len` 4 and 32 run either way.

**Author(s)**

Hiori Kino (GitHub nim-hrkn), The Institute of Statistical Mathematics, hkn999@yahoo.co.jp

**Licensing**

By submitting this pull request, I agree, that my contribution will be included in LAMMPS and redistributed under either the
GNU General Public License version 2 (GPL v2) or the GNU Lesser General Public License version 2.1 (LGPL v2.1).

**Artificial Intelligence (AI) Tools Usage**

By submitting this pull request, I confirm that AI tools were used. All code changes in this pull request were drafted with
Claude Code (Anthropic Claude) under my direction: locating the bug, the first version of the fix (buffer-growth checks in
`comm_brick.cpp`), the current version (`forward_comm_dynamic()` / `reverse_comm_dynamic()` in `Comm`, `CommBrick` and
`CommTiled`, and their two calls in `pair_mliap_kokkos.cpp`), and the resolution of the merge conflict with develop of
2026-12-15. The same tool drafted this description and my comments in this pull request and ran the builds and tests reported
in them. I reviewed the changes, the test results and the texts, and I post all communications myself.

**Backward Compatibility**

No change for inputs. Pair styles that set `comm_forward` / `comm_reverse` before `Comm::init()` are unaffected (the
checks never trigger); styles that set them later now get correctly sized buffers instead of a heap overflow.

**Implementation Notes**

The checks mirror the ones `borders()` performs (`maxforward*smax > maxsend -> grow_send`, `maxforward*rmax > maxrecv ->
grow_recv`) but use the actual `nsize` of the call and the per-swap `sendnum` / `recvnum`. `grow_send(n, 0)` frees and
reallocates (contents are not needed before packing). `CommKokkos` inherits the host path from `CommBrick`, so KOKKOS
host runs are covered without further changes. Verified with LAMMPS `stable_30Sep2026` plus this patch (KOKKOS Serial +
ML-IAP + PYTHON, shared library): `MLIAPUnified` models with `forward_exchange`/`reverse_exchange` widths 4, 32, 128 and 256
on 1 and 4 ranks; MatterSim-v1-5M, NequIP-OAM-L and MACE-MPA-0 ML-IAP models give the same energies as the GPU
(`CommKokkos` device path) run within float32 round-off; the `examples/mliap` unified LJ example is unchanged.
`make check-whitespace` passes.

**Post Submission Checklist**

- [x] The feature or features in this pull request is complete
- [x] Licensing information is complete
- [x] Corresponding author information is complete
- [x] AI tools attribution is included
- [x] The source code follows the LAMMPS formatting guidelines
- [x] The feature has been verified to work with the CMake based build system

**Further Information, Files, and Links**

ML-IAP Kokkos coupling: `src/KOKKOS/mliap_unified_couple_kokkos.pyx` (`forward_exchange`, `reverse_exchange`),
`src/KOKKOS/pair_mliap_kokkos.cpp` (`forward_comm`, `reverse_comm` set `comm_forward = comm_reverse = vec_len` at call time).
