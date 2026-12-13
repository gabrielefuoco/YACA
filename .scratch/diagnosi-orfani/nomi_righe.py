"""nomi_righe.py — i NOMI delle righe servite sul PROFILO REALE, con la prova che li sostiene.

PERCHE' ESISTE (E40). Il nome di una riga veniva deciso quasi solo dalle keyword dei SEMI, mentre i
titoli serviti dicono molto piu' chiaramente di cosa parla la riga. Questo script serve a misurare
il PRIMA/DOPO del naming senza ricostruire i semi a mano: legge il dump di produzione
(`/tmp/semi_prod.json`, scritto da `semiDi` sul DB — vedi README.md di questa cartella), serve le
righe con `interessi.scaffali` e stampa, per ogni riga con >= 2 semi:

  nome · fonte · confidenza · semi · primi titoli serviti · keyword candidate della Regola 1
  (etichetta, copertura sui titoli serviti, IDF, se compare nei semi) · diag della regola vincente.

COSI' SI VEDE se un nome e' sostenuto dai titoli (copertura) oltre che dai semi, e si misura il
COSTO del naming in ms per riga (budget: < 10 ms).

COME SI ESEGUE (container yaca-bench, codice della worktree in /tmp/diag2):
    PYTHONPATH=/tmp/diag2:/app/services python .scratch/diagnosi-orfani/nomi_righe.py [--out /tmp/x.json]

L'output JSON e' la fotografia utilizzabile per il diff PRIMA -> DOPO.
"""
from __future__ import annotations

import json
import os
import sys
import time
from collections import Counter

sys.path.insert(0, "/app/services")
sys.path.insert(0, os.environ.get("DIAG_CODE", "/tmp/diag2"))

import numpy as np  # noqa: E402

import graph.interessi as I  # noqa: E402
import graph.tassonomia as T  # noqa: E402
from graph import canon as K  # noqa: E402
from graph.etichette_kw import ETICHETTE_KW, STRUCTURAL_KEYWORDS  # noqa: E402
from graph.runtime import bench_scaffali_v2 as B  # noqa: E402
from graph.runtime.engine import Engine  # noqa: E402

SEMI_PROD = os.environ.get("SEMI_PROD", "/tmp/semi_prod.json")
N_TITOLI_NOME = int(os.environ.get("NAMING_KW_TOP_TITOLI", "8"))


def semi_fedeli(med: str) -> list[dict]:
    """I semi veri del proprietario, medium per medium (stessa lettura di diagnosi_finale.py)."""
    v = json.load(open(SEMI_PROD))[med if med != "series" else "tv"]
    tipi, plays = dict(v["tipi"]), dict(v["plays"])
    return [
        {
            "key": ("movie:" if med == "movie" else "tv:") + str(int(k)),
            "plays": float(plays.get(str(k), 1.0)),
            "tipo": tipi.get(str(k), "watched"),
        }
        for k, _w in v["seeds"]
    ]


def _titolo(md: dict | None, r: int) -> str:
    if md is None or r < 0:
        return "?"
    try:
        return str(md["TIT"][r])
    except Exception:
        return "?"


def _candidati_kw(titoli_kws: list[set[str]], seed_union: set[str], metadati: dict) -> list[dict]:
    """Le keyword in mappa condivise dai primi titoli serviti, con copertura e se sono nei semi."""
    n = len(titoli_kws)
    if n == 0:
        return []
    cnt: Counter[str] = Counter()
    for kws in titoli_kws:
        for kw in kws:
            if kw in ETICHETTE_KW and kw not in STRUCTURAL_KEYWORDS:
                cnt[kw] += 1
    out = [
        {
            "kw": kw,
            "etichetta": ETICHETTE_KW[kw],
            "copertura": round(c / n, 3),
            "nei_semi": kw in seed_union,
        }
        for kw, c in sorted(cnt.items(), key=lambda x: (-x[1], x[0]))[:5]
        if c / n >= 0.25
    ]
    return out


def main(argv: list[str]) -> int:
    out_path = "/tmp/nomi_righe.json"
    for i, a in enumerate(argv):
        if a == "--out" and i + 1 < len(argv):
            out_path = argv[i + 1]

    eng = Engine.carica_transizione(os.environ.get("YACA_TRANSIZIONE_PATH"))
    W = I.carica_matrice_affinita(os.environ.get("YACA_VICINI_PATH"))
    keys, row_of, _n, _is_tv = K.titoli()
    metadati = K.metadati()
    kw_tuple = I._carica_tfidf_keywords()
    kw_names, X_kw = kw_tuple if kw_tuple is not None else ([], None)

    # Tempo e diag del naming: si aggancia la funzione usata da interessi.py (import per nome).
    tempi: list[float] = []
    orig_nomina = I.assegna_etichetta_cluster
    diags: dict[str, dict] = {}

    def _nominatore(ev, *args, **kwargs):
        d: dict = {}
        try:
            t0 = time.perf_counter()
            nome, fonte, conf, entry = orig_nomina(ev, *args, diag=d, **kwargs)
        except TypeError:
            # codice PRIMA di E40: nessun parametro diag
            d = {}
            t0 = time.perf_counter()
            nome, fonte, conf, entry = orig_nomina(ev, *args, **kwargs)
        tempi.append(1000.0 * (time.perf_counter() - t0))
        diags[nome] = d
        return nome, fonte, conf, entry

    I.assegna_etichetta_cluster = _nominatore  # type: ignore[assignment]
    T.assegna_etichetta_cluster = _nominatore  # type: ignore[assignment]

    pos_base = B._imposta_parametri(0.50, 1.0, 1, 0.0, True)
    righe_out: list[dict] = []
    try:
        for med in ("movie", "series"):
            semi = semi_fedeli(med)
            diag_cl: dict = {}
            t0 = time.perf_counter()
            shelves = I.scaffali(
                eng,
                semi,
                n=B.RIGHE_DEFAULT,
                medium=med,
                W_aff=W,
                cap=B.PER_RIGA_DEFAULT,
                esclusi=[s["key"] for s in semi],
                cand_cap=B.PER_RIGA_DEFAULT,
                diagnostica=diag_cl,
            )
            costo_ms = 1000.0 * (time.perf_counter() - t0)
            print(f"\n===== {med}: {len(shelves)} righe · {costo_ms:.0f} ms totali =====")
            for sh in shelves:
                semi_riga = [semi[i]["key"] for i in (sh.seeds_indices or []) if i < len(semi)]
                titoli_riga = [str(t.get("key", "")) for t in (sh.titoli or [])]
                n_primi = titoli_riga[:N_TITOLI_NOME]
                titoli_kws: list[set[str]] = []
                if X_kw is not None:
                    for k in n_primi:
                        r_t = eng.row_of.get(k, -1)
                        if r_t is not None and 0 <= int(r_t) < eng.n:
                            titoli_kws.append(I._get_member_kws(int(r_t), kw_names, X_kw))
                seed_kws: list[set[str]] = []
                if X_kw is not None:
                    for k in semi_riga:
                        r_s = eng.row_of.get(k, -1)
                        if r_s is not None and 0 <= int(r_s) < eng.n:
                            seed_kws.append(I._get_member_kws(int(r_s), kw_names, X_kw))
                seed_union = {kw for s in seed_kws for kw in s}
                nomi_titoli = [_titolo(metadati, eng.row_of.get(k, -1)) for k in n_primi[:6]]
                nomi_semi = [_titolo(metadati, eng.row_of.get(k, -1)) for k in semi_riga[:4]]
                rec = {
                    "medium": med,
                    "nome": sh.nome,
                    "fonte": sh.nome_fonte,
                    "conf": sh.confidenza,
                    "n_semi": len(semi_riga),
                    "semi": nomi_semi,
                    "titoli": nomi_titoli,
                    "candidati_kw": _candidati_kw(titoli_kws, seed_union, metadati),
                    "diag": diags.get(sh.nome, {}),
                }
                righe_out.append(rec)
                cand = rec["candidati_kw"][:3]
                cand_txt = " | ".join(
                    f"{c['etichetta']}({c['kw']}) cov={c['copertura']:.0%}"
                    f"{'·semi' if c['nei_semi'] else ''}"
                    for c in cand
                ) or "nessuna keyword in mappa"
                print(
                    f"  [{rec['fonte']:>16s} conf={rec['conf']:.2f}] {rec['nome']}\n"
                    f"      semi={', '.join(nomi_semi)} [{rec['n_semi']}]\n"
                    f"      primi={', '.join(nomi_titoli)}\n"
                    f"      kw: {cand_txt}",
                    flush=True,
                )
    finally:
        B._ripristina_parametri(pos_base)
        I.assegna_etichetta_cluster = orig_nomina  # type: ignore[assignment]
        T.assegna_etichetta_cluster = orig_nomina  # type: ignore[assignment]

    n_righe = len(righe_out)
    named = sum(1 for r in righe_out if r["fonte"] in ("keyword", "tassonomia"))
    print(
        f"\nrighe servite {n_righe} · nominate {named} ({100.0 * named / max(n_righe, 1):.0f}%) · "
        f"costo naming {np.mean(tempi) if tempi else 0.0:.2f} ms/riga (max "
        f"{max(tempi) if tempi else 0.0:.2f})"
    )
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(
            {
                "righe": righe_out,
                "named": named,
                "n_righe": n_righe,
                "ms_per_riga": round(float(np.mean(tempi)) if tempi else 0.0, 3),
            },
            f,
            indent=1,
            ensure_ascii=False,
        )
    print(f"scritto {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
