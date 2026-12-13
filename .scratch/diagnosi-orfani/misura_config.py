"""misura_config.py — misura del PROFILO REALE per ogni configurazione (fase 1 + fase 2).

PERCHE' ESISTE. `diagnosi_finale.py` misura una configurazione per volta (metrica come argomento) e
stampa solo la sorte dei semi. Il brief E39 chiede, per OGNI configurazione (`grafo` di produzione, A =
`ppr-rarita`, B = `antihub`, e le varianti con Leiden-CPM + potatura): orfani film/serie, numero e
dimensione delle comunita', i quattro indici del cruscotto e i TITOLI dei gruppi.

COSA MISURA, per configurazione:
  · orfani  = semi del profilo che non compaiono in nessuna riga servita (mini-righe comprese);
  · comunita' = righe servite con >= 2 semi, con taglia e titoli (cosi' si vede se un gruppo e' un
    interesse vero o un accozzo);
  · i quattro indici: `metriche_qualita_righe` del banco (singleton_row_rate, cluster_seed_coverage,
    mean_seeds_per_cluster, named_cluster_rate);
  · `badP` esatto e `catBadP` di catalogo sui membri delle righe (`metro.valuta_riga`).

COME SI ESEGUE (dentro yaca-bench, codice della worktree in /tmp/diag2):
    PYTHONPATH=/tmp/diag2:/app/services python .scratch/diagnosi-orfani/misura_config.py grafo ppr-rarita antihub
Con `grafo,leiden` si accende anche CLUSTERING_PARTIZIONATORE=leiden-cpm e CLUSTERING_AMMISSIONE_POTA.

I semi NON si ricostruiscono a mano: si leggono dal dump di PRODUZIONE (`/tmp/semi_prod.json`, scritto
da `semiDi` sul DB: `{movie: {seeds, tipi, plays}, tv: {...}}`). Vedi README.md di questa cartella.
"""
from __future__ import annotations

import json
import os
import sys
import time

sys.path.insert(0, "/app/services")
sys.path.insert(0, "/tmp/diag2")

import numpy as np

import graph.interessi as I
import graph.parametri as P
from graph import canon as K
from graph.runtime import bench_scaffali_v2 as B
from graph.runtime import metro as M
from graph.runtime.engine import Engine

SEMI_PROD = os.environ.get("SEMI_PROD", "/tmp/semi_prod.json")


def semi_fedeli(med: str) -> list[dict]:
    """I semi veri del proprietario, medium per medium (stessa lettura di diagnosi_finale.py)."""
    v = json.load(open(SEMI_PROD))[med]
    tipi, plays = dict(v["tipi"]), dict(v["plays"])
    return [
        {
            "key": ("movie:" if med == "movie" else "tv:") + str(int(k)),
            "plays": float(plays.get(str(k), 1.0)),
            "tipo": tipi.get(str(k), "watched"),
        }
        for k, _w in v["seeds"]
    ]


def _configura(nome: str) -> dict:
    """Accende la configurazione richiesta e ritorna lo stato precedente da ripristinare."""
    prev = {
        "CLUSTERING_METRICA": P.CLUSTERING_METRICA,
        "CLUSTERING_PARTIZIONATORE": getattr(P, "CLUSTERING_PARTIZIONATORE", "correlation"),
        "CLUSTERING_AMMISSIONE_POTA": getattr(P, "CLUSTERING_AMMISSIONE_POTA", False),
    }
    pezzi = [p.strip() for p in nome.split("+") if p.strip()]
    for p in pezzi:
        if p in ("leiden", "leiden-cpm"):
            P.CLUSTERING_PARTIZIONATORE = "leiden-cpm"
        elif p == "pota":
            P.CLUSTERING_AMMISSIONE_POTA = True
        else:
            P.CLUSTERING_METRICA = p
    return prev


def _ripristina(prev: dict) -> None:
    for k, v in prev.items():
        setattr(P, k, v)


def misura(eng, W, X_cat, keys, row_of, metadati, nome: str) -> dict:
    prev = _configura(nome)
    try:
        righe_tot: list[int] = []
        semi_tutti: list[dict] = []
        for med in ("movie", "series"):
            s = semi_fedeli("movie" if med == "movie" else "tv")
            semi_tutti.extend(s)
        righe = np.asarray([row_of[s["key"]] for s in semi_tutti if s["key"] in row_of], dtype=np.int64)
        n_film = sum(1 for s in semi_tutti if s["key"].startswith("movie:") and s["key"] in row_of)
        n_serie = len(righe) - n_film
        S = B._S_metrica(righe, W)
        archi = M.archi_positivi(S)
        pos_base = B._imposta_parametri(0.50, 1.0, 1, 0.0, True)
        try:
            righe_servite: dict[str, list] = {}
            t0 = time.perf_counter()
            for med in ("movie", "series"):
                semi_med = semi_fedeli("movie" if med == "movie" else "tv")
                diag: dict = {}
                shelves = I.scaffali(
                    eng,
                    semi_med,
                    n=B.RIGHE_DEFAULT,
                    medium=med,
                    W_aff=W,
                    cap=B.PER_RIGA_DEFAULT,
                    esclusi=[s["key"] for s in semi_med],
                    cand_cap=B.PER_RIGA_DEFAULT,
                    diagnostica=diag,
                )
                righe_servite[med] = (shelves, semi_med, diag)
            costo_ms = 1000.0 * (time.perf_counter() - t0)
        finally:
            B._ripristina_parametri(pos_base)

        # membri in righe LOCALI per il metro: si mappa posizione -> riga canonica UNA volta
        out_med: dict[str, dict] = {}
        for med, (shelves, semi_med, diag) in righe_servite.items():
            semi_validi = [s for s in semi_med if s["key"] in row_of]
            righe_med = np.asarray([row_of[s["key"]] for s in semi_validi], dtype=np.int64)
            row_to_local = {int(r): i for i, r in enumerate(righe_med.tolist())}
            in_riga: set[int] = set()
            cluster_titoli: list[tuple[str, list[str]]] = []
            membri_locali: list[list[int]] = []
            for sh in shelves:
                idx = [int(i) for i in (getattr(sh, "seeds_indices", None) or ())]
                in_riga.update(idx)
                if len(idx) < 2:
                    continue
                titoli = [
                    str(metadati["TIT"][row_of[semi_validi[i]["key"]]])
                    for i in idx
                    if i < len(semi_validi)
                ]
                cluster_titoli.append((str(sh.nome), titoli))
                membri_locali.append(
                    B._righe_membri_shelf(sh, row_of, row_to_local, len(semi_validi))
                )
            orfani = [i for i in range(len(semi_validi)) if i not in in_riga]
            orfani_titoli = [str(metadati["TIT"][righe_med[i]]) for i in orfani]
            qual = B.metriche_qualita_righe(shelves[: B.RIGHE_DEFAULT], len(semi_validi))
            S_med = B._S_metrica(righe_med, W)
            pool = M.pool_riferimento([M.archi_positivi(S_med)])
            giudizi = {"borsa": [], "cat": []}
            for mb in membri_locali:
                if len(mb) < 2:
                    continue
                giudizi["borsa"].append(M.valuta_riga(M.coppie(S_med[np.ix_(mb, mb)]), pool))
                if X_cat is not None:
                    Sc = M.sim_catalogo(X_cat, [int(x) for x in righe_med])
                    giudizi["cat"].append(M.valuta_riga(M.coppie(Sc[np.ix_(mb, mb)]), M.pool_riferimento([M.archi_positivi(Sc)])))
            agg = M.aggrega_righe(giudizi["borsa"])
            agg_cat = M.aggrega_righe(giudizi["cat"]) if giudizi["cat"] else {}
            out_med[med] = {
                "righe": len(shelves),
                "semi": len(semi_validi),
                "orfani": len(orfani),
                "orfani_titoli": orfani_titoli,
                "cluster": [len(t) for _, t in cluster_titoli],
                "titoli": cluster_titoli,
                "qualita": qual,
                "badp": agg.get("badp", 0.0),
                "copertura": agg.get("copertura", 0.0),
                "catbp": agg_cat.get("badp", float("nan")),
                "fuori_canone": len(semi_med) - len(semi_validi),
            }
        n_cluster = sum(len(v["cluster"]) for v in out_med.values())
        dims = sorted(
            [s for v in out_med.values() for s in v["cluster"]], reverse=True
        )
        return {
            "config": nome,
            "metrica": P.CLUSTERING_METRICA,
            "partizionatore": P.CLUSTERING_PARTIZIONATORE,
            "pota": bool(P.CLUSTERING_AMMISSIONE_POTA),
            "semi_in_canone": int(len(righe)),
            "film": n_film,
            "serie": n_serie,
            "archi_positivi": int(archi.size),
            "costo_ms_per_profilo": round(costo_ms, 1),
            "n_comunita": n_cluster,
            "dim_comunita": dims,
            "singleton_row_rate": round(
                float(np.mean([v["qualita"]["singleton_row_rate"] for v in out_med.values()])), 1
            ),
            "cluster_seed_coverage": round(
                float(
                    np.mean(
                        [
                            v["qualita"]["cluster_seed_coverage"]
                            for v in out_med.values()
                        ]
                    )
                ),
                1,
            ),
            "mean_seeds_per_cluster": round(
                float(np.mean([v["qualita"]["mean_seeds_per_cluster"] for v in out_med.values()])), 1
            ),
            "named_cluster_rate": round(
                float(np.mean([v["qualita"]["named_cluster_rate"] for v in out_med.values()])), 1
            ),
            "orfani_film": out_med["movie"]["orfani"],
            "orfani_serie": out_med["series"]["orfani"],
            "media": out_med,
        }
    finally:
        _ripristina(prev)


def main(argv: list[str]) -> int:
    configs = argv or ["grafo", "ppr-rarita", "antihub", "ppr-rarita+leiden+pota", "antihub+leiden+pota"]
    eng = Engine.carica_transizione(os.environ.get("YACA_TRANSIZIONE_PATH"))
    W = I.carica_matrice_affinita(os.environ.get("YACA_VICINI_PATH"))
    keys, row_of, _n, _is_tv = K.titoli()
    metadati = K.metadati()
    X_cat = B._carica_catalogo_metro()
    out = []
    for cfg in configs:
        t0 = time.perf_counter()
        r = misura(eng, W, X_cat, keys, row_of, metadati, cfg)
        r["wall_s"] = round(time.perf_counter() - t0, 1)
        out.append(r)
        print(
            f"[{cfg}] semi {r['semi_in_canone']} (film {r['film']}/serie {r['serie']}) · "
            f"orfani film {r['orfani_film']} serie {r['orfani_serie']} · comunita {r['n_comunita']} "
            f"{r['dim_comunita'][:8]} · sing {r['singleton_row_rate']}% cov {r['cluster_seed_coverage']}% "
            f"semi/cl {r['mean_seeds_per_cluster']} nom {r['named_cluster_rate']}% · "
            f"{r['costo_ms_per_profilo']} ms",
            flush=True,
        )
        for med in ("movie", "series"):
            m = r["media"][med]
            print(
                f"    {med}: righe {m['righe']} · cluster {len(m['cluster'])} {m['cluster']} · "
                f"badP {m['badp']:.1f}% (cop {m['copertura']:.0f}%) · catBadP {m['catbp']:.1f}%",
                flush=True,
            )
            for nome, titoli in m["titoli"]:
                print(f"      - {nome[:52]}: {', '.join(t[:34] for t in titoli[:6])}", flush=True)
            if m["orfani_titoli"]:
                print(f"      ORFANI: {', '.join(t[:30] for t in m['orfani_titoli'][:12])}", flush=True)
    if len(argv) == 0 or os.environ.get("MISURA_OUT"):
        dest = os.environ.get("MISURA_OUT", "/tmp/misura_config.json")
        with open(dest, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=2, ensure_ascii=False)
        print(f"\nscritto {dest}", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
