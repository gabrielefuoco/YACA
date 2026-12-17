"""sweep_lift.py — lo sweep della soglia del lift (ticket 22), sul banco dei 40 profili.

    py -3 .scratch/tema-prima/sweep_lift.py 5      # soglia 5 (e 15 per l'ambientazione = 3x)
    py -3 .scratch/tema-prima/sweep_lift.py 0      # gate SPENTO: il riferimento del giro 5a

Scrive `dump-lift<N>.json` con la stessa forma di `dump-<tag>.json`, cosi' audit.py e conferme.py
girano invariati. Il numero si passa da riga di comando e NON si scrive in `parametri.py`: la soglia
di prodotto e' una sola, quella scelta con questa misura, e sta nell'unica tabella (`SCHEDA`).
"""
from __future__ import annotations

import sys

sys.path.insert(0, "services")
sys.path.insert(0, ".scratch/tema-prima")

import graph.parametri as P  # noqa: E402

_soglia = float(sys.argv[1])
P.NAMING_LIFT_MIN = _soglia
P.NAMING_LIFT_MIN_AMBIENTE = 3.0 * _soglia

import misura  # noqa: E402

tag = f"lift{int(_soglia)}"
path = misura.scarica(tag)
m = misura.analizza(path)
print(f"\n=== lift {_soglia} (ambiente {3.0 * _soglia}) — {path} ===")
for k, v in m.items():
    print(f"  {k:32s} {v}")
