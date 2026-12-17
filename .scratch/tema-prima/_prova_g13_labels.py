"""Prova rapida: quante righe si perdono togliendo le etichette demografiche dal ramo `tema`."""
from __future__ import annotations
import json, pathlib, sys, time
sys.path.insert(0, "services")
import graph.canon as K
from graph.interessi import scaffali
from graph.servizio import get_engine_v45
from graph import tassonomia as T
from graph.etichette_kw import ETICHETTE_KW

SPENTE = [("based on manga", "Dal manga"), ("shounen", "Shōnen"), ("seinen", "Seinen"),
          ("shoujo", "Shōjo"), ("nazi", "Nazismo"), ("nazi occupation", "Occupazione nazista")]

def run(profili, ripristina: bool):
    if ripristina:
        for kw, lab in SPENTE:
            ETICHETTE_KW[kw] = lab
        T._KWS_MAPPA_CACHE = None
    eng = get_engine_v45()
    out = []
    for f in profili:
        p = json.load(open(f, encoding="utf-8"))
        for med in ("movie", "series"):
            shs = scaffali(engine=eng, semi=p["semi"], medium=med, n=16, cap=100)
            for sh in shs:
                out.append((f.stem, med, sh.nome, sh.nome_fonte, len(sh.titoli)))
    return out

if __name__ == "__main__":
    prof = sorted(pathlib.Path(".scratch/profili_sintetici").glob("profilo_0[1-8]_*.json"))
    a = run(prof, False)
    print("senza etichette g13:", len(a))
    for r in a:
        print("  ", r)
    b = run(prof, True)
    print("con etichette g13:", len(b))
    for r in b:
        print("  ", r)
    sa = {(x[0], x[1], x[2]) for x in a}
    sb = {(x[0], x[1], x[2]) for x in b}
    print("\nSPARITE:", sorted(sb - sa))
    print("NUOVE:", sorted(sa - sb))
