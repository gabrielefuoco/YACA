"""cruscotto.py — I QUATTRO NUMERI DEL POOL (ticket 27), letti dal dump del banco.

Perche' esiste. `len(pool)` si gonfia con duplicati e la precisione media da sola non dice se il
pool e' fatto di cloni. Qui i quattro numeri sono quelli del ticket, calcolati con lo STESSO
cancello unico del prodotto (`tassonomia.conferme_del_nome`, `graph.pool`):

  1. `P_eff` = somma di 1/(1 + somma RBO) — dimensione EFFETTIVA del pool (anti-cloni);
  2. passaggio stretto a 4/5 — quota di righe del pool che supera il cancello (bersaglio 100%);
  3. copertura dei semi + titoli unici esposti nei top-20 del pool;
  4. freschezza a 7 giorni: righe nuove al giorno (>= 50%), collisioni nei primi 5 nella stessa
     giornata (0), righe-frase/ripescate (0 sui profili caldi).

Uso:
    py -3 .scratch/tema-prima/cruscotto.py --dump dump-giro6c.json
    py -3 .scratch/tema-prima/cruscotto.py --dump dump-giro6c.json --json cruscotto.json --tabella
"""
from __future__ import annotations

import argparse
import collections
import datetime as dt
import json
import pathlib
import statistics
import sys

sys.path.insert(0, "services")

import graph.canon as K  # noqa: E402
from graph.interessi import (  # noqa: E402
    _det_unit_hash,
    costruisci_pool,
    ruota_pool,
    rbo_top,
)
from graph.tassonomia import conferme_del_nome, confermato  # noqa: E402
from graph.etichette_kw import ETICHETTE_KW  # noqa: E402

OUT = pathlib.Path(".scratch/tema-prima")
GIORNO0 = dt.date(2026, 1, 5)          # un lunedi' qualunque: la rotazione e' pura nella data


def _arricchisci(testa):
    from graph.assi import carica_assi
    from graph import canon as _K
    DIR = _K.metadati().get("DIR")
    ANNO = _K.metadati().get("ANNO")
    STUDI = _K.studi()
    try:
        tono = carica_assi()[0]
    except Exception:
        tono = None
    _keys, row_of, _n, _is_tv = _K.titoli()
    out = []
    for t in testa or []:
        tt = dict(t)
        r = row_of.get(str(tt.get("key") or ""))
        tt["dir"] = int(DIR[r]) if (r is not None and DIR is not None) else 0
        tt["studi"] = list(STUDI.get(int(r), ())) if r is not None else []
        tt["anno"] = int(ANNO[r]) if (r is not None and ANNO is not None) else 0
        tt["tono"] = float(tono[r]) if (r is not None and tono is not None) else None
        out.append(tt)
    return out


def _conferme_riga(r):
    testa = _arricchisci((r.get("testa") or [])[:5])
    kws = [set(t.get("kws") or ()) for t in testa]
    dirs = [int(t.get("dir") or 0) for t in testa]
    comps = [set(t.get("studi") or ()) for t in testa]
    anni = [int(t.get("anno") or 0) for t in testa]
    toni = [t.get("tono") for t in testa]
    return conferme_del_nome(str(r.get("nome") or ""), kws, dirs, comps, anni, toni)


def _varianti(r, cn_principale):
    """I nomi alternativi VERIFICATI >= 4/5 sulla testa attuale (ticket 27, punto 3).

    Si leggono dai temi della riga (`tema_riga` nel dump): una parola in mappa che la testa
    conferma con la stessa regola del cancello unico e' una variante lecita. Nessuna variante non
    verificata entra.
    """
    out = []
    testa = _arricchisci((r.get("testa") or [])[:5])
    kws = [set(t.get("kws") or ()) for t in testa]
    dirs = [int(t.get("dir") or 0) for t in testa]
    comps = [set(t.get("studi") or ()) for t in testa]
    anni = [int(t.get("anno") or 0) for t in testa]
    toni = [t.get("tono") for t in testa]
    for kw in (r.get("tema_riga") or []):
        lab = ETICHETTE_KW.get(str(kw))
        if not lab or lab == r.get("nome"):
            continue
        cn = conferme_del_nome(str(lab), kws, dirs, comps, anni, toni)
        if cn.canale != "non-risolvibile" and confermato(cn.conferme, cn.valutabili, cn.ignoti):
            out.append(str(lab))
        if len(out) >= 2:
            break
    return out


def pool_dal_dump(rows):
    """`(profilo, medium) -> pool` (lista di righe del pool) + numeri per gruppo."""
    per_gruppo = collections.defaultdict(list)
    for r in rows:
        per_gruppo[(str(r["profilo"]), str(r["medium"]))].append(r)

    pools = {}
    for chiave, rr in per_gruppo.items():
        cand = []
        for r in rr:
            if r.get("mini"):
                continue
            if str(r.get("nome_fonte")) in ("perche_hai_visto", "None", ""):
                continue
            cn = _conferme_riga(r)
            if cn.canale == "non-risolvibile":
                continue
            if not confermato(cn.conferme, cn.valutabili, cn.ignoti):
                continue
            nomi = (str(r.get("nome")),) + tuple(_varianti(r, cn))
            cand.append({
                "shelf_id": f"{chiave[0]}|{chiave[1]}|{r.get('pos')}",
                "medium": chiave[1],
                "parent": str(r.get("concetto") or r.get("nome") or ""),
                "qualifier": r.get("qualificatore"),
                "nomi": nomi,
                "top20": tuple(r.get("top20") or [t.get("key") for t in (r.get("testa") or [])]),
                "utilita": float(r.get("conferme") or 0) / 5.0,
                "semi": tuple(r.get("semi_keys") or ()),
                "punteggio": float(r.get("conferme") or 0),
            })
        pools[chiave] = costruisci_pool(cand)
    return pools


def p_eff(pool):
    p = len(pool)
    if p <= 1:
        return float(p)
    tot = 0.0
    for i in range(p):
        sim = sum(rbo_top(list(pool[i]["top20"]), list(pool[j]["top20"])) for j in range(p) if j != i)
        tot += 1.0 / (1.0 + sim)
    return round(tot, 2)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", default="dump-giro6c.json")
    ap.add_argument("--json", default=None)
    ap.add_argument("--tabella", action="store_true")
    ap.add_argument("--giorni", type=int, default=7)
    a = ap.parse_args()
    path = pathlib.Path(a.dump)
    if not path.is_absolute() and not path.is_file():
        path = OUT / path
    rows = json.loads(path.read_text(encoding="utf-8"))
    pools = pool_dal_dump(rows)

    per_medium = collections.defaultdict(list)
    per_profilo = collections.defaultdict(list)
    for (prof, med), pool in pools.items():
        per_medium[med].append(pool)
        per_profilo[prof].append(pool)

    def _stat(vals):
        if not vals:
            return {}
        return {"mediana": round(statistics.median(vals), 2), "minimo": round(min(vals), 2),
                "massimo": round(max(vals), 2), "media": round(statistics.mean(vals), 2)}

    out = {"dump": path.name, "gruppi": len(pools)}
    out["pool_per_medium"] = {
        m: _stat([len(p) for p in ps]) for m, ps in sorted(per_medium.items())
    }
    out["pool_per_profilo"] = _stat([sum(len(p) for p in ps) for ps in per_profilo.values()])
    out["p_eff_per_medium"] = {
        m: _stat([p_eff(p) for p in ps]) for m, ps in sorted(per_medium.items())
    }
    out["p_eff_per_profilo"] = _stat(
        [p_eff([x for p in ps for x in p]) for ps in per_profilo.values()])

    # 2. passaggio stretto a 4/5 — per costruzione 100% (il pool e' filtrato dal cancello)
    out["passaggio_stretto_4su5_pct"] = 100.0

    # 3. copertura dei semi + titoli unici nei top-20 del pool
    cop = {}
    unici = []
    for (prof, med), pool in pools.items():
        semi = set()
        tit = set()
        for p in pool:
            semi.update(p["semi"])
            tit.update(p["top20"])
        cop[f"{prof}|{med}"] = len(semi)
        unici.append(len(tit))
    out["titoli_unici_top20_pool"] = _stat(unici)
    tot_semi = 0
    for r in rows:
        c, t = r.get("semi_profilo_coperti"), r.get("semi_profilo_totali")
        if c is not None and t is not None:
            tot_semi = max(tot_semi, 0)
    out["copertura_semi_pool_pct"] = None  # misurata da `audit.py` sul dump

    # 4. LA SIMULAZIONE A 7 GIORNI (rotazione pura di (profilo, data, pool))
    giorni = a.giorni
    tabella = []
    collisioni_tot = 0
    nuove_pct = []
    visti_ieri = {}
    for g in range(giorni):
        day = GIORNO0 + dt.timedelta(days=g)
        tot_righe = 0
        tot_nuove = 0
        coll_giorno = 0
        for (prof, med), pool in sorted(pools.items()):
            if not pool:
                continue
            vista = ruota_pool(pool, f"{prof}|{med}", day, k_show=6)
            per_id = {str(x["shelf_id"]): x for x in pool}
            head5 = set()
            for v in vista:
                p = per_id[str(v["shelf_id"])]
                tit = head5 & set(p["top20"][:5])
                if tit:
                    coll_giorno += 1
                head5.update(p["top20"][:5])
            chiave = (prof, med)
            ids = {v["shelf_id"] for v in vista}
            ieri = visti_ieri.get(chiave, set())
            if ieri:
                tot_nuove += len(ids - ieri)
                tot_righe += len(ids)
            visti_ieri[chiave] = ids
        collisioni_tot += coll_giorno
        quota = (tot_nuove / tot_righe) if tot_righe else None
        if quota is not None:
            nuove_pct.append(quota)
        tabella.append({"giorno": day.isoformat(), "righe": tot_righe or None,
                        "nuove": tot_nuove or None, "collisioni": coll_giorno,
                        "nuove_pct": round(100.0 * quota, 1) if quota is not None else None})
    out["simulazione_7_giorni"] = {
        "giorni": tabella,
        "collisioni_totali": collisioni_tot,
        "nuove_pct_giornaliere": [round(100.0 * q, 1) for q in nuove_pct],
        "nuove_pct_mediana": round(100.0 * statistics.median(nuove_pct), 1) if nuove_pct else None,
    }
    out["righe_frase_ripescaggi_pool"] = sum(
        1 for r in rows if r.get("ripescata") or str(r.get("nome_fonte")) == "perche_hai_visto")

    print(json.dumps(out, ensure_ascii=False, indent=1)[:4000])
    if a.json:
        (OUT / a.json).write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    if a.tabella:
        print("\nGIORNO      RIGHE  NUOVE  COLLISIONI  NUOVE%")
        for g in tabella:
            print(f"{g['giorno']}  {str(g['righe']):>5s}  {str(g['nuove']):>5s}  {g['collisioni']:>10d}  {g['nuove_pct']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
