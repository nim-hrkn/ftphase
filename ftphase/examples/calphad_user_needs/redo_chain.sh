#!/bin/bash
cd "$(dirname "$0")"; export OMP_NUM_THREADS=3; P=../../../env/ftphase/bin/python
while pgrep -f "defect_interaction_cell[s].py check" >/dev/null; do sleep 30; done
for n in B32 Al3Li Al2Li3 Al4Li9; do $P redo_unverified.py $n > out/9_redo_$n.log 2>&1 & done; wait; echo done > out/9_redo.done
