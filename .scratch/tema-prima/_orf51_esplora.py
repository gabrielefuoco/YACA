"""_orf51_esplora.py — i 29 semi orfani del profilo vero: keyword, sinonimi, e perche' restano fuori.

Solo lettura: non tocca il motore. Serve a scegliere l'ambito del ticket 52 (sinonimi solo orfani).
"""
from __future__ import annotations

import json
import sys

sys.path.insert(0, "services")

import graph.canon as K  # noqa: E402
import graph.parametri as P  # noqa: E402
from graph.interessi import _carica_tfidf_keywords, _get_member_kws, scaffali  # noqa: E402
from graph.servizio import get_engine_v45  # noqa: E402
from graph import tassonomia as T  # noqa: E402

ORFANI = [
    "movie:73", "movie:101", "movie:10830", "movie:15999", "movie:50531", "movie:454639",
    "movie:730047", "movie:823219", "movie:872585", "movie:889675", "movie:1184918",
    "tv:246", "tv:1100", "tv:1420", "tv:1668", "tv:26867", "tv:37854", "tv:46004",
    "tv:46296", "tv:46298", "tv:66120", "tv:79788", "tv:94997", "tv:136315", "tv:158373",
    "tv:196950", "tv:224372", "tv:259140", "tv:272418",
]


def main() -> int:
    engine = get_engine_v45()
    meta = K.metadati()
    TIT = meta["TIT"]
    names, X = _carica_tfidf_keywords()
    syn = T.carica_sinonimi()
    P.KW_SINONIMI_ATTIVO = True          # solo per leggere l'artefatto via T (nessuna chiamata al motore)
    P.KW_SINONIMI_ATTIVO = False

    payload = json.load(open(".scratch/payload_reale.json", encoding="utf-8"))
    righe_nomi: dict[str, list[tuple[str, set[str], str]]] = {"movie": [], "series": []}
    tot = cop = 0
    for med, blocco in payload["media"].items():
        m_type = "series" if med == "series" else "movie"
        pref = "tv" if m_type == "series" else "movie"
        chiavi, semi = [], []
        import time as _tm
        adesso_ms = _tm.time() * 1000.0
        for tid in blocco["seeds"]:
            key = f"{pref}:{int(tid)}"
            if key not in engine.row_of:
                continue
            chiavi.append(key)
            v = {"key": key, "tipo": blocco["tipi"].get(tid, "watched"),
                 "plays": float(blocco.get("plays", {}).get(tid, 1.0)), "medium": m_type}
            ts = blocco.get("ultimaVisione", {}).get(tid)
            if ts:
                v["eta_giorni"] = max(0.0, (adesso_ms - float(ts)) / 86_400_000.0)
            semi.append(v)
        righe = scaffali(engine=engine, semi=semi, medium=m_type, n=16, cap=100)
        tot += len(chiavi)
        for sh in righe:
            cop += sum(1 for s_ in sh.seeds_indices if 0 <= int(s_) < len(chiavi))
            sig: set[str] = set()
            for parte in T.parti_del_nome(sh.nome):
                pr = T.prova_del_nome(parte)
                if pr is not None and not pr.vuota:
                    sig |= set(pr.kws)
            righe_nomi[m_type].append((sh.nome, sig, str(sh.nome_fonte)))
    print(f"copertura {cop}/{tot}")

    print("\n=== RIGHE SERVITE: firma del nome (keyword) ===")
    for m, rr in righe_nomi.items():
        for nome, sig, fonte in rr:
            print(f"  [{m}] {nome!r:36s} fonte={fonte:12s} kws={sorted(sig)}")

    print("\n=== I 29 ORFANI ===")
    for key in ORFANI:
        r = engine.row_of.get(key)
        if r is None:
            continue
        kws = sorted(_get_member_kws(int(r), names, X))
        m = "series" if key.startswith("tv:") else "movie"
        # sinonimi dei suoi keyword (solo se la keyword ha artefatto)
        espansi = []
        for k in kws:
            s = syn.get(k) or ()
            if s:
                espansi.append((k, sorted(s)))
        print(f"\n{key:14s} {str(TIT[r])[:44]:46s} [{m}] kws={kws}")
        for k, s in espansi:
            print(f"     {k!r} -> {s}")
        # quale riga della home il seme confermerebbe con i sinonimi?
        for nome, sig, fonte in righe_nomi[m]:
            if not sig:
                continue
            base = set(kws) & sig
            esp = set(kws) | {x for _k, s in espansi for x in s}
            withsyn = esp & sig
            if withsyn - base:
                print(f"     -> riga {nome!r}: NUOVO match via sinonimo {sorted((withsyn-base))} (base {sorted(base)})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
