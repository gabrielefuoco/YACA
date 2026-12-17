"""ablation_orfani.py — il banco SENZA la regola dei semi orfani (ticket 23): il "prima".

    py -3 .scratch/tema-prima/ablation_orfani.py

Stesso codice, stesso lift: si spegne solo `ORFANI_RIGHE_MAX` (=0). Serve a misurare la copertura
dei semi PRIMA e DOPO con lo stesso strumento, invece di confrontare numeri presi con due script.
"""
import sys
sys.path.insert(0, "services")
sys.path.insert(0, ".scratch/tema-prima")

import graph.parametri as P

P.ORFANI_RIGHE_MAX = 0

import misura

path = misura.scarica("orfani0")
m = misura.analizza(path)
for k, v in m.items():
    print(f"  {k:32s} {v}")
