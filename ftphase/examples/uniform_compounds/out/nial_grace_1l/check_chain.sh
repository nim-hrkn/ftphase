#!/bin/bash
cd "$(dirname "$0")/../.."; export OMP_NUM_THREADS=2; P=../../../env/ftphase/bin/python; O=out/nial_grace_1l
$P run_defects.py nial_grace_1l check B2 2,4,8,12 20,30,40 > $O/B2_check.log 2>&1; $P run_defects.py nial_grace_1l check L12 2,4,8,12 20,30 > $O/L12_check.log 2>&1; $P run_defects.py nial_grace_1l check Ni2Al3 2,4,8,12 > $O/Ni2Al3_check.log 2>&1; $P run_defects.py nial_grace_1l check NiAl3 2,4,8,12 > $O/NiAl3_check.log 2>&1; echo done > $O/check.done
