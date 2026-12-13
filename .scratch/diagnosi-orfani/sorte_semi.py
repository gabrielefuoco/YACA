"""Diagnosi: da dove vengono gli «orfani» del profilo reale, e quanti sono davvero.

Tre semi ricostruiti a confronto:
  A. FEDELE       — come li manda la produzione: `tmdbId` della libreria + limiti di `semiDi`;
  B. VECCHIA      — la ricostruzione usata finora: suffisso numerico di `itemId` (tt.../kitsu:...);
  C. VECCHIA MISTA — B passata a scaffali() per tutti e due i medium insieme, che e' il modo in cui
     e' nato il numero «28 serie su 28 orfane».

La sorte di ogni seme viene LETTA da `diagnostica["clusters"]` (righe canoniche), non dedotta:
«orfano» distingue isolato al clustering, scartato dopo, e mai entrato.
"""
import json
import re
import sys

sys.path.insert(0, "/app/services")
sys.path.insert(0, "/tmp/diag")  # CODICE DELLA WORKTREE (strumentato): deve vincere su /app/services

import numpy as np
from graph import canon as K
import graph.parametri as P
import graph.interessi as I
from graph.runtime.engine import Engine

eng = Engine.carica_transizione("/app/services/graph/data/v46-transizione/pota100-lineare.npz")
W = I.carica_matrice_affinita("/app/services/graph/data/v46-vicini100/vicini-top100.npz")
keys, row_of, N, is_tv = K.titoli()
m = K.metadati()
TIT = m.get("TIT")
ANNO = np.asarray(m["ANNO"])

prod = json.load(open("/tmp/semi_prod.json"))
old = json.load(open("/tmp/seeds_reoz.json"))
print("CLUSTERING_METRICA attiva:", P.CLUSTERING_METRICA)


def num(v):
    mm = re.search(r"(\d+)$", str(v) or "")
    return int(mm.group(1)) if mm else None


def semi_fedeli(med):
    v = prod["movie" if med == "movie" else "tv"]
    tipi, plays = dict(v["tipi"]), dict(v["plays"])
    out = []
    for k, _w in v["seeds"]:
        out.append({
            "key": ("movie:" if med == "movie" else "tv:") + str(int(k)),
            "plays": float(plays.get(str(k), 1.0)),
            "tipo": tipi.get(str(k), "watched"),
        })
    return out


def semi_vecchi():
    out, visti = [], set()
    for h in old["hist"]:
        t = num(h["tmdbId"])
        if not t:
            continue
        k = ("movie:" if h["type"] == "movie" else "tv:") + str(t)
        if k in visti:
            continue
        visti.add(k)
        out.append({"key": k, "plays": float(h.get("ep") or 1), "tipo": "watched"})
    for it in old["items"]:
        if it["removed"] or not str(it["id"]).startswith(("tt", "tmdb:")):
            continue
        t = num(it["id"])
        if not t:
            continue
        k = ("tv:" if it["type"] in ("series", "tv", "anime") else "movie:") + str(t)
        if k in visti:
            continue
        visti.add(k)
        out.append({"key": k, "plays": 1.0, "tipo": "library"})
    return out


def misura(etichetta, semi, medio):
    pref = "movie:" if medio == "movie" else "tv:"
    chiavi = [s["key"] for s in semi]
    # Solo i semi del medium chiesto: con semi misti un seme dell'altro medium non e' un orfano di
    # questa chiamata (verrebbe servito nella propria).
    dentro = [k for k in chiavi if k in row_of and k.startswith(pref)]
    fuori = [k for k in chiavi if k not in row_of and k.startswith(pref)]
    diag: dict = {}
    sh = I.scaffali(eng, semi, n=10, medium=medio, W_aff=W, cap=60, cand_cap=60, diagnostica=diag)
    sorte = diag.get("clusters") or {}
    riga_sorte = {}
    for cat, righe_cat in sorte.items():
        for r in righe_cat:
            riga_sorte.setdefault(int(r), []).append(cat)

    righe = [int(row_of[k]) for k in dentro]
    pos = {i: righe[p] for p, i in enumerate(range(len(righe)))}
    pos_cluster = set()
    pos_mini = set()
    for x in sh:
        target = pos_mini if getattr(x, "is_miniriga", False) else pos_cluster
        for p in x.seeds_indices:
            if p < len(righe):
                target.add(righe[p])
    non_serviti = [k for k in dentro if int(row_of[k]) not in (pos_cluster | pos_mini)]
    solo_mini = [k for k in dentro if int(row_of[k]) in pos_mini and int(row_of[k]) not in pos_cluster]

    print(f"\n===== {etichetta} medium={medio}: semi={len(semi)} in_canone={len(dentro)} fuori_canone={len(fuori)}")
    print(f"      righe={len(sh)} (cluster={sum(1 for x in sh if not getattr(x,'is_miniriga',False))}, "
          f"mini={sum(1 for x in sh if getattr(x,'is_miniriga',False))})"
          f"  semi in cluster={len(pos_cluster)}  solo-mini={len(solo_mini)}  NON SERVITI={len(non_serviti)}")
    if fuori:
        print("      fuori canone:", ", ".join(fuori))
    if "scartati_medium" in sorte:
        print(f"      scartati_medium (taglio cross-medium DOPO il clustering)={len(set(sorte['scartati_medium']))}")
    for k in non_serviti:
        r = int(row_of[k])
        cat = ",".join(riga_sorte.get(r, ["NON CLASSIFICATO"]))
        print(f"      ORFANO {k:14s} {str(TIT[r])[:40]:42s} {int(ANNO[r]):5d}  -> {cat}")
    # quanto e' lontana la coppia rifiutata dalla soglia di coesione
    for k in non_serviti:
        r = int(row_of[k])
        if "scartati_coesione" in riga_sorte.get(r, []):
            pass
    return len(non_serviti), len(fuori), len(set(sorte.get("scartati_medium", [])))


ris = {}
for med, medio in (("movie", "movie"), ("series", "series")):
    ris[f"fedele_{medio}"] = misura("A FEDELE (tmdbId, per-medium)", semi_fedeli(med), medio)
for med, medio in (("movie", "movie"), ("series", "series")):
    ris[f"vecchia_{medio}"] = misura(
        "B VECCHIA (itemId, per-medium)",
        [s for s in semi_vecchi() if s["key"].startswith("movie:" if med == "movie" else "tv:")],
        medio,
    )

print("\n########## C: riproduzione del «28 su 28» (semi misti in una sola chiamata) ##########")
tutti = semi_vecchi()
for medio in ("series", "movie"):
    ris[f"vecchia_mista_{medio}"] = misura("C VECCHIA MISTA", tutti, medio)

print("\nRIEPILOGO", json.dumps(ris))
