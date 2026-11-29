#!/bin/bash
# defect-configuration Monte Carlo chain for one compound of any system: chain_ce.sh <system> <compound> [harvest rounds]
cd "$(dirname "$0")"; export OMP_NUM_THREADS=${NT:-2}; P=${PY:-../../../env/ftphase/bin/python}; s=$1; c=$2; n=${3:-3}
{ $P defect_ce_mc.py $s $c cells; $P defect_ce_mc.py $s $c check; $P defect_ce_mc.py $s $c fit || exit 1
for it in $(seq 1 $n); do $P defect_ce_mc.py $s $c harvest; $P defect_ce_mc.py $s $c cells; $P defect_ce_mc.py $s $c check; $P defect_ce_mc.py $s $c compare; $P defect_ce_mc.py $s $c fit; done
$P defect_ce_mc.py $s $c mc; echo CHAIN_DONE; } > out/$s/ce_${c}_chain.log 2>&1
