"""Diagnosi orfani — fedelta' dei semi e sorte di ogni seme nel percorso vero.

Uso (dentro yaca-graph, codice della worktree in /tmp/diag):
    python /tmp/diagnosi_finale.py            # metriche con CLUSTERING_METRICA di default
    CLUSTERING_METRICA=borsa python ...       # per la sensibilita' alla metrica

Misure:
 1. quanti semi vede davvero la produzione (tmdbId + limiti semiDi) e quanti ne inventava la
    vecchia ricostruzione (suffisso numerico di `itemId`);
 2. quali di quei semi hanno un nome nel DB diverso dal titolo del canone (id sbagliato);
 3. la sorte di ogni seme del profilo fedele: in cluster / solo mini-riga / non servito,
    e per i non serviti se erano `isolated` o scartati DOPO il clustering (diagnostica).
"""
import json
import re
import sys

sys.path.insert(0, "/app/services")
sys.path.insert(0, "/tmp/diag")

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
METRICA = sys.argv[1] if len(sys.argv) > 1 else str(P.CLUSTERING_METRICA)
# `CLUSTERING_METRICA` e' un attributo del modulo, NON una variabile d'ambiente letta da `_param`:
# per cambiarla in una misura si scrive l'attributo (come facevano gli esperimenti E26-E31).
P.CLUSTERING_METRICA = METRICA


def num(v):
    mm = re.search(r"(\d+)$", str(v) or "")
    return int(mm.group(1)) if mm else None


def semi_fedeli(med):
    v = prod[med]
    tipi, plays = dict(v["tipi"]), dict(v["plays"])
    return [
        {
            "key": ("movie:" if med == "movie" else "tv:") + str(int(k)),
            "plays": float(plays.get(str(k), 1.0)),
            "tipo": tipi.get(str(k), "watched"),
        }
        for k, _w in v["seeds"]
    ]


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


def nomi_db():
    """chiave canonica (tmdbId) -> nome nel DB, per gli item mappati della libreria + storia."""
    out = {}
    for it in old["items"]:
        if it["removed"]:
            continue
        # il nome DB non e' indicizzato per tmdbId nel dump: si ricava dai soli id `tmdb:`
        if str(it["id"]).startswith("tmdb:"):
            t = num(it["id"])
            med = "tv" if it["type"] in ("series", "tv", "anime") else "movie"
            if t:
                out[f"{med}:{t}"] = it.get("name")
    return out


def fedelta():
    fed = {med: semi_fedeli(med) for med in ("movie", "tv")}
    n_fed = sum(len(v) for v in fed.values())
    vec = semi_vecchi()
    s_fed = {s["key"] for v in fed.values() for s in v}
    s_vec = {s["key"] for s in vec}
    print(f"SEMI: produzione fedele={n_fed} (movie={len(fed['movie'])}, tv={len(fed['tv'])}) "
          f"| vecchia ricostruzione={len(vec)} (in canone={sum(1 for k in s_vec if k in row_of)})")
    print(f"      solo nella vecchia (finti)={len(s_vec - s_fed)} | solo nella fedele (persi)={len(s_fed - s_vec)}")
    nomi = nomi_db()
    incoerenti = []
    for k in sorted(s_vec & set(row_of)):
        nome = nomi.get(k)
        r = row_of[k]
        tit = str(TIT[r])
        if nome and str(nome).lower()[:8] not in tit.lower():
            incoerenti.append((k, nome, tit, int(ANNO[r])))
    print(f"      in canone con NOME DIVERSO dal titolo (id sbagliato): {len(incoerenti)}")
    for k, nome, tit, anno in incoerenti:
        print(f"        {k:14s} DB={str(nome)[:30]:32s} canone={tit[:32]:34s} {anno}")


def misura(semi, medio, etichetta):
    pref = "movie:" if medio == "movie" else "tv:"
    dentro = [s["key"] for s in semi if s["key"] in row_of and s["key"].startswith(pref)]
    diag: dict = {}
    sh = I.scaffali(eng, semi, n=10, medium=medio, W_aff=W, cap=60, cand_cap=60, diagnostica=diag)
    sorte = diag.get("clusters") or {}
    riga_sorte = {}
    for cat, righe_cat in sorte.items():
        for r in righe_cat:
            riga_sorte.setdefault(int(r), []).append(cat)
    righe = [int(row_of[k]) for k in dentro]
    in_cluster, in_mini = set(), set()
    for x in sh:
        target = in_mini if getattr(x, "is_miniriga", False) else in_cluster
        target |= {righe[p] for p in x.seeds_indices if p < len(righe)}
    non_serviti = [k for k in dentro if int(row_of[k]) not in (in_cluster | in_mini)]
    # Autocontrollo dell'invariante: ogni seme del medium deve comparire almeno in una categoria,
    # e i serviti devono venire da un cluster o da un recupero dell'ibrido.
    coperte = set(int(r) for r in sorte.get("isolati", [])) | set(int(r) for r in sorte.get("cluster", []))
    coperte |= set(int(r) for r in sorte.get("scartati_medium", []))
    coperte |= set(int(r) for r in sorte.get("scartati_dimensione", []))
    mancanti = [r for r in righe if r not in coperte]
    serviti_da_cluster = set(int(r) for r in sorte.get("cluster", [])) | set(int(r) for r in sorte.get("recuperati_ibrido", []))
    serviti_illegali = sorted(in_cluster - serviti_da_cluster)
    print(f"      autocontrollo: semi non classificati={len(mancanti)} "
          f"serviti senza cluster={len(serviti_illegali)}")
    print(f"\n== {etichetta} medio={medio} metrica={METRICA}: semi={len(dentro)} "
          f"in cluster={len(in_cluster & {int(row_of[k]) for k in dentro})} "
          f"solo-mini={len(in_mini - in_cluster)} NON SERVITI={len(non_serviti)}")
    for k in non_serviti:
        r = int(row_of[k])
        cat = ",".join(riga_sorte.get(r, ["NON CLASSIFICATO"]))
        print(f"   ORFANO {k:14s} {str(TIT[r])[:40]:42s} {int(ANNO[r]):5d} -> {cat}")
    return len(non_serviti)


fedelta()
for medio in ("movie", "series"):
    misura(semi_fedeli("movie" if medio == "movie" else "tv"), medio, "FEDELE")
