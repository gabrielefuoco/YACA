"""misura.py — una passata sul banco dei 40 profili, tutte le metriche di `tema-prima`.

Perche' uno script solo: una passata costa ~10 minuti (40 profili x 2 medium, `scaffali` con
`n=16`, `cap=100`). Rifare la misura per ogni metrica significherebbe pagarla cinque volte.
Qui si scarica una volta il DUMP di tutte le righe servite (`.scratch/tema-prima/dump-<tag>.json`)
e poi si analizza il dump quante volte si vuole, anche a mano.

    py -3 .scratch/tema-prima/misura.py --tag dopo02
    py -3 .scratch/tema-prima/misura.py --confronta prima.json dopo.json

Metriche (le definizioni sono quelle dei ticket, non altre):
  · righe / righe nominate / mini-righe / fallback
  · caso A: fra le righe servite con >= 2 semi, quota di quelle i cui SEMI non condividono
    nessuna keyword rara (idf >= 3, in almeno meta' dei semi). Ticket 02: <= 5%.
  · caso B: tema nei semi ma non fra i primi 8 titoli serviti (definizione di `diagnosi_tema.py`).
  · caso D: tema nei semi E nei titoli, ma il naming non ha prodotto un nome (ticket 01).
  · tema in >= 3 dei primi 5 titoli, fra le righe che hanno un tema (ticket 03: >= 85%).
  · nome diverso dal tema (ticket 04: 0), righe con nome duplicato (ticket 04: 0).
  · righe servite che contengono il proprio tema in >= 3 dei primi 5 titoli (ticket 05).

Il dump contiene anche i titoli: serve alla tornata in cieco e alle verifiche a mano.
"""
from __future__ import annotations

import collections
import json
import os
import pathlib
import sys

sys.path.insert(0, "services")

import numpy as np  # noqa: E402

import graph.canon as K  # noqa: E402
import graph.parametri as P  # noqa: E402
from graph.etichette_kw import ETICHETTE_KW, STRUCTURAL_KEYWORDS  # noqa: E402
from graph.interessi import _carica_tfidf_keywords, scaffali  # noqa: E402
from graph.servizio import get_engine_v45  # noqa: E402
from graph.tassonomia import TASSONOMIA_36  # noqa: E402

SRC = pathlib.Path(".scratch/profili_sintetici")
OUT = pathlib.Path(".scratch/tema-prima")
IDF_TEMA_RIGA = 3.0     # definizione dei casi A/B/C/D (quella di `diagnosi_tema.py`)
IDF_TEMA = 5.0          # definizione di "tema" del ticket 02


def _idf(names, X):
    N = X.shape[0]
    df = np.asarray((X > 0).sum(axis=0)).ravel()
    return {names[c]: float(np.log(N / max(df[c], 1))) for c in range(len(names))}


def _kws(X, names, r):
    s, e = X.indptr[r], X.indptr[r + 1]
    return frozenset(names[c] for c in X.indices[s:e])


def temi(sets, idf, idf_min):
    if len(sets) < 2:
        return []
    need = max(2, int(np.ceil(len(sets) / 2.0)))
    cnt = collections.Counter(k for s in sets for k in s if idf.get(k, 0.0) >= idf_min)
    out = [(k, c) for k, c in cnt.items() if c >= need]
    out.sort(key=lambda kc: (-kc[1], -idf[kc[0]], kc[0]))
    return out


def scarica(tag: str) -> pathlib.Path:
    engine = get_engine_v45()
    names, X = _carica_tfidf_keywords()
    idf = _idf(names, X)
    _, row_of, _, _ = K.titoli()
    TIT = K.metadati()["TIT"]
    righe_dump = []
    copertura: dict[str, dict] = {}
    limite = int(os.environ.get("MISURA_LIMITE", "0") or 0)   # solo per smoke test; il banco e' 40
    profili = sorted(SRC.glob("profilo_*.json"))
    for f in profili[:limite] if limite else profili:
        p = json.load(open(f, encoding="utf-8"))
        # I SEMI DEL PROFILO PER MEDIUM (ticket 23): il denominatore della copertura. Un profilo
        # dichiara i suoi semi come chiavi `movie:<id>` / `tv:<id>`, ed e' esattamente il metro con
        # cui `scaffali` conta `covered_seeds`.
        _semi_profilo = [str(s.get("key") or s.get("titolo") or "") for s in p["semi"]]
        _semi_profilo = [s for s in _semi_profilo if s]
        # GLI INDICI DI `seeds_indices` SONO QUELLI DEI SEMI ENTRATI NEL CANONE (`scaffali` salta i
        # semi fuori canone), quindi la chiave si legge da questa lista allineata, non da `p["semi"]`.
        _chiavi_canone = [str(s.get("key") or "") for s in p["semi"]]
        _chiavi_canone = [k for k in _chiavi_canone if k and k in engine.row_of]
        for med in ("movie", "series"):
            t0 = __import__("time").perf_counter()
            shs = scaffali(engine=engine, semi=p["semi"], medium=med, n=16, cap=100)
            dt = __import__("time").perf_counter() - t0
            _pref = "tv:" if med in ("tv", "series") else "movie:"
            _tot_med = {s for s in _semi_profilo if s.startswith(_pref)}
            _coperti: set[str] = set()
            _i0 = len(righe_dump)          # inizio del gruppo (profilo, medium) nel dump
            for pos, sh in enumerate(shs):
                semi_rows = []
                semi_sets = []
                for m in sh.semi_membri:
                    key = f"{'tv' if m['medium'] in ('tv', 'series') else 'movie'}:{m['tmdbId']}"
                    r = engine.row_of.get(key)
                    semi_rows.append({"key": key, "titolo": m.get("titolo")})
                    semi_sets.append(_kws(X, names, r) if r is not None else frozenset())
                testa = []
                for t in (sh.titoli or [])[:12]:
                    key = t.get("key") if isinstance(t, dict) else str(t)
                    r = engine.row_of.get(key)
                    testa.append({"key": key, "titolo": str(TIT[r]) if r is not None else key,
                                  "kws": sorted(_kws(X, names, r)) if r is not None else []})
                # TEMA CANONICO RICALCOLATO DAL DUMP (ticket 07): nominabile = ha un'etichetta in
                # `ETICHETTE_KW`; condivisa da >= max(2, ceil(n/2)) semi; presente in >= 1 dei
                # primi 5 titoli serviti. Non passa da `tema_riga`: e' il controllo indipendente.
                _need = max(2, int(np.ceil(len(semi_sets) / 2.0))) if semi_sets else 0
                _cnt = collections.Counter(
                    k for st in semi_sets for k in st if k in ETICHETTE_KW
                )
                _cand = [(k, c) for k, c in _cnt.items() if c >= _need]
                _testa_kw = set().union(*[set(t["kws"]) for t in testa[:5]]) if testa else set()
                _cand = [(k, c) for k, c in _cand if k in _testa_kw]
                _cand.sort(key=lambda kc: (-kc[1], -idf[kc[0]], kc[0]))
                # I SEMI DELLA RIGA (ticket 23): senza questa lista la copertura dei semi non e'
                # misurabile dal dump, perche' `semi` sono i MEMBRI (quello che l'utente legge nel
                # popup) e non i semi della riga.
                _semi_keys = []
                for _s in sh.seeds_indices:
                    if 0 <= int(_s) < len(_chiavi_canone):
                        _semi_keys.append(str(_chiavi_canone[int(_s)]))
                _coperti.update(_semi_keys)
                righe_dump.append({
                    "profilo": f.stem.split("_")[1] + "_" + f.stem.split("_")[2],
                    "gruppo": p["gruppo"],
                    "medium": med,
                    "pos": pos,
                    "nome": sh.nome,
                    "nome_fonte": sh.nome_fonte,
                    "size": int(sh.size),
                    "semi_membri_n": len(getattr(sh, "semi_membri", None) or []),
                    "mini": bool(getattr(sh, "is_miniriga", False)),
                    "semi": semi_rows,
                    "semi_keys": _semi_keys,
                    "semi_profilo_totali": len(_tot_med),
                    "semi_profilo_coperti": None,   # riempito dopo (dipende dalla riga finale)
                    "tema_riga": [k for k, _c in _cand],
                    "tema_shelf": [t[0] for t in (getattr(sh, "tema", None) or ())],
                    "conferme": int(getattr(sh, "_conferme", -1)),
                    "ripescata": bool(getattr(sh, "_ripescata", False)),
                    # TICKET 21: quale voce ha dato il nome per un FATTO (regista/studio). `None`
                    # = il nome viene da una keyword (o la riga non ha nome). Senza questo campo
                    # la copertura di una voce strutturale non e' misurabile dal dump.
                    "voce_strutturale": getattr(sh, "_voce_strutturale", None),
                    # TICKET 26: il concetto del blueprint e il qualificatore strutturale (faccetta)
                    "concetto": getattr(sh, "_concetto_label", None),
                    "qualificatore": getattr(sh, "_qualificatore", None),
                    # TICKET 27: le chiavi dei primi 20 titoli (RBO@20 del pool e rotazione)
                    "top20": [str(t.get("key") or "") for t in (sh.titoli or [])[:20]],
                    # TICKET 47 (G13-1): TUTTA la lista servita (chiavi, in ordine). Serve al gate
                    # «0 FALSE sull'INTERA sh.titoli» — il campo `testa` copre solo i primi 12.
                    "serviti": [str(t.get("key") or "") for t in (sh.titoli or [])],
                    "temi_3": [[k, c] for k, c in temi(semi_sets, idf, IDF_TEMA_RIGA)],
                    "temi_5": [[k, c] for k, c in temi(semi_sets, idf, IDF_TEMA)],
                    "testa": testa,
                    "purity_12": float(getattr(sh, "_purity_12", 0.0) or 0.0),
                    "anime": bool(getattr(sh, "anime", False)),
                    "ms": round(1000.0 * dt, 1),
                })
            # LA COPERTURA SI CHIUDE DOPO TUTTE LE RIGHE del gruppo (profilo, medium): un seme puo'
            # essere coperto da una riga che viene dopo, e il numero dev'essere quello finale.
            _n_cop = len(_tot_med & _coperti)
            for _r in righe_dump[_i0:]:
                _r["semi_profilo_totali"] = len(_tot_med)
                _r["semi_profilo_coperti"] = _n_cop
            copertura[f"{f.stem.split('_')[1]}_{f.stem.split('_')[2]}|{med}"] = {
                "semi_totali": len(_tot_med), "semi_coperti": _n_cop,
                "quota": round(_n_cop / max(len(_tot_med), 1), 3), "righe": len(shs),
            }
        print(f"  {f.stem}: {sum(1 for r in righe_dump if r['profilo'].split('_')[0] == f.stem.split('_')[1])} "
              "righe cum.", file=sys.stderr, flush=True)
    out = OUT / f"dump-{tag}.json"
    out.write_text(json.dumps(righe_dump, ensure_ascii=False, indent=0), encoding="utf-8")
    # LA COPERTURA DEI SEMI (ticket 23), per (profilo, medium): un artefatto a parte perche' e' un
    # numero per GRUPPO, non per riga, e il dump resta la lista delle righe servite.
    (OUT / f"copertura-{tag}.json").write_text(
        json.dumps(copertura, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    return out


def _in_mappa(k):
    if k in ETICHETTE_KW:
        return True
    return any(k in e.keywords for e in TASSONOMIA_36)


def analizza(path: pathlib.Path) -> dict:
    rows = json.loads(pathlib.Path(path).read_text(encoding="utf-8"))
    profili = sorted({(r["profilo"]) for r in rows})
    tot = len(rows)
    nominate = sum(1 for r in rows if r["nome_fonte"] != "perche_hai_visto")
    mini = sum(1 for r in rows if r["mini"])
    fb = sum(1 for r in rows if r["nome_fonte"] == "perche_hai_visto")
    cluster_rows = [r for r in rows if not r["mini"] and r["size"] >= 2]

    A = B = C = D = 0
    con_tema = 0
    tema_testa5 = 0
    nome_diverso_dal_tema = 0
    # I casi A/B/C/D riguardano le righe SENZA NOME (e' la definizione di `diagnosi_tema.py`:
    # le righe gia' nominate non sono un problema di tema, sono un problema di nome).
    senza_nome = [r for r in cluster_rows if r["nome_fonte"] == "perche_hai_visto"]
    for r in senza_nome:
        t3 = [k for k, _ in r["temi_3"]]
        t5 = [k for k, _ in r["temi_5"]]
        kws_testa = [set(t["kws"]) for t in r["testa"][:8]]
        tema_titoli = None
        for k in t3:
            if sum(1 for s in kws_testa if k in s) >= max(2, len(kws_testa) / 2):
                tema_titoli = k
                break
        if not t3 and tema_titoli is None:
            A += 1
        elif t3 and tema_titoli is None:
            B += 1
        elif not t3 and tema_titoli is not None:
            C += 1
        else:
            D += 1

    # Metriche del ticket 03/04: su TUTTE le righe di cluster, non solo su quelle senza nome.
    with_tema = [r for r in cluster_rows if r["temi_5"]]
    for r in with_tema:
        temi_riga = [k for k, _ in r["temi_5"]]
        con_tema += 1
        primi5 = [set(t["kws"]) for t in r["testa"][:5]]
        # Il tema puo' essere piu' di una keyword (ticket 04 ammette il composto): "conferma" =
        # almeno uno dei titoli della testa porta almeno una keyword del tema.
        if sum(1 for s in primi5 if s & set(temi_riga)) >= 3:
            tema_testa5 += 1
        # "Nome diverso dal tema" (ticket 04). Tre esiti sono LEGITTIMI e non contano:
        #   · la saga: una collezione TMDB esatta sta prima del tema per disegno (ticket 04, punto 1);
        #   · l'arricchimento tassonomico, se la voce contiene il tema (punto 3);
        #   · il composto `A · B`: basta che UNA delle etichette del tema sia nel nome.
        if r["nome_fonte"] == "saga":
            continue
        etichette_tema = [ETICHETTE_KW[k] for k in temi_riga if k in ETICHETTE_KW]
        if any(e in r["nome"] for e in etichette_tema):
            continue
        if r["nome_fonte"] == "tassonomia":
            voce = next((e for e in TASSONOMIA_36 if e.nome == r["nome"]), None)
            if voce and any(k in (set(voce.keywords) | set(voce.firma or ())) for k in temi_riga):
                continue
        nome_diverso_dal_tema += 1

    nomi_per_profilo = collections.defaultdict(list)
    for r in rows:
        if r["nome_fonte"] != "perche_hai_visto":
            nomi_per_profilo[r["profilo"]].append(r["nome"])
    dup = sum(len(v) - len(set(v)) for v in nomi_per_profilo.values())

    # --- METRICHE DEL TICKET 13 (definizione unica: il tema canonico del ticket 07) ---
    # `tema_riga` = la keyword in mappa condivisa da meta' dei semi e presente nei primi 5 titoli
    # serviti. Il nome deve contenerne l'etichetta (o essere l'arricchimento tassonomico che la
    # contiene), altrimenti il nome dice una cosa che i titoli non mostrano.
    def _nome_contiene_tema(r: dict) -> bool:
        # Il confronto e' col tema DELLA RIGA (`tema_shelf`, quello che ha prodotto il nome).
        # `tema_riga` e' il ricalcolo indipendente dai semi+testa del dump, e serve come secondo
        # controllo: dopo `FUSIONE_IMPRONTA` i due divergono, perche' la fusione aggiorna
        # `seeds_indices` e `size` ma NON `semi_membri` (difetto trovato misurando, vedi report).
        tema = r.get("tema_shelf") or r.get("tema_riga") or []
        if r["nome_fonte"] == "saga":
            return True                      # fatto esatto: esente per disegno
        etichette = [ETICHETTE_KW[k] for k in tema if k in ETICHETTE_KW]
        if not etichette:
            return r["nome_fonte"] in ("perche_hai_visto",)
        if any(e in r["nome"] for e in etichette):
            return True
        if r["nome_fonte"] == "tassonomia":
            voce = next((e for e in TASSONOMIA_36 if e.nome == r["nome"]), None)
            if voce and any(k in (set(voce.keywords) | set(voce.firma or ())) for k in tema):
                return True
        return False

    con_tema_13 = [r for r in cluster_rows if r.get("tema_riga")]
    tema_13_in3 = sum(
        1 for r in con_tema_13
        if sum(1 for t in r["testa"][:5] if set(t["kws"]) & set(r["tema_riga"])) >= 3
    )
    nome_diverso_13 = sum(1 for r in cluster_rows if not _nome_contiene_tema(r))

    def _nome_contiene_tema_ricalcolato(r: dict) -> bool:
        tema = r.get("tema_riga") or []
        if r["nome_fonte"] == "saga":
            return True
        etichette = [ETICHETTE_KW[k] for k in tema if k in ETICHETTE_KW]
        if not etichette:
            return r["nome_fonte"] == "perche_hai_visto"
        if any(e in r["nome"] for e in etichette):
            return True
        if r["nome_fonte"] == "tassonomia":
            voce = next((e for e in TASSONOMIA_36 if e.nome == r["nome"]), None)
            if voce and any(k in (set(voce.keywords) | set(voce.firma or ())) for k in tema):
                return True
        return False

    nome_diverso_13_ric = sum(
        1 for r in cluster_rows if not _nome_contiene_tema_ricalcolato(r)
    )
    nominate_di_cluster = sum(1 for r in cluster_rows if r["nome_fonte"] != "perche_hai_visto")
    refill = [r for r in cluster_rows if r.get("ripescata")]
    refill_in3 = sum(
        1 for r in refill
        if r.get("tema_riga")
        and sum(1 for t in r["testa"][:5] if set(t["kws"]) & set(r["tema_riga"])) >= 3
    )
    per_profilo = collections.Counter(r["profilo"] for r in rows)
    mini_per_profilo = collections.Counter(r["profilo"] for r in rows if r["mini"])
    # Definizione del ticket 08/13: righe NOMINATE + MINI per coppia profilo/medium (le mini-righe
    # contano come righe servite: sono il paracadute dei semi forti, non un buco).
    coppie = collections.Counter((r["profilo"], r["medium"]) for r in rows)
    coppie_nominate = collections.Counter(
        (r["profilo"], r["medium"]) for r in rows
        if r["mini"] or r["nome_fonte"] != "perche_hai_visto"
    )

    casi = A + B + C + D
    # LA COPERTURA DEI SEMI (ticket 23): per (profilo, medium) quanti semi del profilo finiscono
    # in almeno una riga servita. Il denominatore e' il numero di semi del profilo in QUEL medium,
    # il numeratore l'unione dei semi delle righe — la stessa cosa che conta `covered_seeds`.
    _cop: dict[tuple[str, str], tuple[int, int]] = {}
    for r in rows:
        _k = (r["profilo"], r["medium"])
        _c, _t = r.get("semi_profilo_coperti"), r.get("semi_profilo_totali")
        if _c is None or _t is None:
            continue
        _cop[_k] = (int(_c), int(_t))
    _q = [c / t for c, t in _cop.values() if t > 0]
    _q_med = collections.defaultdict(list)
    for (p_, m_), (c, t) in _cop.items():
        if t > 0:
            _q_med[m_].append(c / t)
    return {
        "profili_sotto_12_righe": sum(1 for v in per_profilo.values() if v < 12),
        "min_righe_profilo": min(per_profilo.values()) if per_profilo else 0,
        "mini_per_profilo": round(float(np.mean(list(mini_per_profilo.get(p, 0) for p in profili))), 1) if profili else 0.0,
        "nominate_su_cluster_pct": round(100.0 * nominate_di_cluster / max(len(cluster_rows), 1), 1),
        "coppie_medium_sotto_6_nominate": sum(1 for k in coppie if coppie_nominate[k] < 6),
        "coppie_medium": len(coppie),
        "tema13_in_3dei5_pct": round(100.0 * tema_13_in3 / max(len(con_tema_13), 1), 1),
        "tema13_righe_con_tema": len(con_tema_13),
        "nome_diverso_dal_tema13": nome_diverso_13,
        "nome_diverso_dal_tema13_ric": nome_diverso_13_ric,
        "righe_ripescate": len(refill),
        "righe_ripescate_con_tema_in3": refill_in3,
        "profili": len(profili),
        "righe": tot,
        "righe_per_profilo": round(tot / max(len(profili), 1), 1),
        "nominate": nominate,
        "nominate_pct": round(100.0 * nominate / max(tot, 1), 1),
        "mini": mini,
        "fallback": fb,
        "fallback_pct": round(100.0 * fb / max(tot, 1), 1),
        "cluster_rows": len(cluster_rows),
        "senza_nome": len(senza_nome),
        "A": A, "B": B, "C": C, "D": D,
        "A_pct_servite": round(100.0 * A / max(tot, 1), 1),
        "A_pct_senza_nome": round(100.0 * A / max(len(senza_nome), 1), 1),
        "B_pct_senza_nome": round(100.0 * B / max(len(senza_nome), 1), 1),
        "D_pct_senza_nome": round(100.0 * D / max(len(senza_nome), 1), 1),
        "con_tema": con_tema,
        "tema_in_3dei5_pct": round(100.0 * tema_testa5 / max(con_tema, 1), 1),
        "nome_diverso_dal_tema": nome_diverso_dal_tema,
        "nomi_duplicati": dup,
        "righe_con_tema_nei_semi_pct": round(100.0 * con_tema / max(len(cluster_rows), 1), 1),
        "tempo_ms_medio_per_chiamata": round(float(np.mean([r["ms"] for r in rows])), 1),
        "semi_coperti_pct_medio": round(100.0 * float(np.mean(_q)), 1) if _q else None,
        "semi_coperti_pct_min": round(100.0 * float(np.min(_q)), 1) if _q else None,
        "semi_coperti_pct_per_medium": {
            m_: round(100.0 * float(np.mean(v)), 1) for m_, v in sorted(_q_med.items())
        },
        "semi_totali_gruppi": sum(t for _c, t in _cop.values()),
        "semi_coperti_gruppi": sum(c for c, _t in _cop.values()),
        "purity_12_media_pct": round(100.0 * float(np.mean(
            [r.get("purity_12", 0.0) for r in rows if r.get("nome_fonte") != "perche_hai_visto"] or [0.0])), 1),
        "purity_12_min_pct": round(100.0 * float(np.min(
            [r.get("purity_12", 0.0) for r in rows if r.get("nome_fonte") != "perche_hai_visto"] or [0.0])), 1),
        "righe_totali": tot,
    }


def main() -> int:
    args = sys.argv[1:]
    if "--analizza" in args:
        m = analizza(OUT / args[args.index("--analizza") + 1])
        for k, v in m.items():
            print(f"  {k:32s} {v}")
        return 0
    if "--confronta" in args:
        i = args.index("--confronta")
        a = analizza(OUT / args[i + 1] if not args[i + 1].startswith(("/", ".")) else args[i + 1])
        b = analizza(OUT / args[i + 2] if not args[i + 2].startswith(("/", ".")) else args[i + 2])
        chiavi = list(a.keys())
        w = max(len(k) for k in chiavi)
        print(f"{'metrica':{w}s} {'prima':>10s} {'dopo':>10s}")
        for k in chiavi:
            print(f"{k:{w}s} {str(a[k]):>10s} {str(b[k]):>10s}")
        return 0

    tag = "corrente"
    if "--tag" in args:
        tag = args[args.index("--tag") + 1]
    print(f"parametri attivi: PROVA_TEMA={getattr(P, 'CLUSTERING_PROVA_TEMA', None)} "
          f"IDF_MIN={getattr(P, 'CLUSTERING_TEMA_IDF_MIN', None)} "
          f"transizione={os.environ.get('YACA_TRANSIZIONE_PATH', 'DEFAULT (pota16!)')}",
          file=sys.stderr)
    path = scarica(tag)
    m = analizza(path)
    print(f"\n=== {tag} — {path} ===")
    for k, v in m.items():
        print(f"  {k:32s} {v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
