"""run_misura.py — lancia `misura.py` con i parametri sovrascritti da riga di comando.

    py -3 .scratch/tema-prima/run_misura.py --tag tema5 --param CLUSTERING_TEMA_IDF_MIN=5

Esiste perche' la misura deve poter girare sullo STESSO codice con soglie diverse (lo sweep del
ticket 02), e perche' `CLUSTERING_PROVA_TEMA` e' un attributo di `graph.parametri`: sovrascriverlo
qui e' l'unico modo per non toccare il default mentre si misura.
"""
from __future__ import annotations

import runpy
import sys
import pathlib

sys.path.insert(0, "services")
import graph.parametri as P  # noqa: E402

args = sys.argv[1:]
resto: list[str] = []
i = 0
while i < len(args):
    if args[i] == "--param":
        nome, _, valore = args[i + 1].partition("=")
        attuale = getattr(P, nome, None)
        if isinstance(attuale, bool):
            nuovo: object = valore.strip().lower() in ("1", "true", "si", "yes", "on")
        elif isinstance(attuale, int):
            nuovo = int(valore)
        elif isinstance(attuale, float):
            nuovo = float(valore)
        else:
            nuovo = valore
        setattr(P, nome, nuovo)
        i += 2
        continue
    resto.append(args[i])
    i += 1

sys.argv = ["misura.py"] + resto
runpy.run_path(str(pathlib.Path(__file__).with_name("misura.py")), run_name="__main__")
