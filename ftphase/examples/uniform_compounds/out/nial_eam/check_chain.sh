#!/bin/bash
cd "$(dirname "$0")/../.."; export OMP_NUM_THREADS=4; P=../../../env/ftphase/bin/python; O=out/nial_eam
$P run_defects.py nial_eam check B2 2,4,8,12 20,30,40/B_rich > $O/B2_check.log 2>&1 &
$P run_defects.py nial_eam check L12 2,4,8,12 20,28,36/B_rich > $O/L12_check.log 2>&1 &
$P run_defects.py nial_eam check Ni2Al3 2,4,8,12 > $O/Ni2Al3_check.log 2>&1 &
$P run_defects.py nial_eam check NiAl3 2,4,8,12 > $O/NiAl3_check.log 2>&1 &
wait; echo done > $O/check_eam.done
