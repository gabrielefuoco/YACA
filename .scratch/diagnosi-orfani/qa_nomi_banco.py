"""qa_nomi_banco.py — i nomi NUOVI del banco, con i titoli serviti accanto (QA a occhio).

PERCHE' ESISTE (E40). `named_cluster_rate` dice quante righe hanno un nome vero, non se il nome
azzecca. Questo script serve lento e leggibile: per ogni caso del banco stampa le righe con nome da
`keyword`/`tassonomia` e i primi titoli serviti, cosi' si vede subito se «Anime shōnen» sta su una
riga di shōnen o se una voce tassonomica e' finita dove non c'entra. Nessuna metrica: solo occhi.

COME SI ESEGUE (container yaca-bench):
    PYTHONPATH=/tmp/diag2:/app/services python .scratch/diagnosi-orfani/qa_nomi_banco.py [--utenti 20]
"""
from __future__ import annotations

import argparse
import os
import sys

sys.path.insert(0, "/app/services")
sys.path.insert(0, os.environ.get("DIAG_CODE", "/tmp/diag2"))

import graph.interessi as I  # noqa: E402
from graph import canon as K  # noqa: E402
from graph.runtime import bench_scaffali_v2 as B  # noqa: E402


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--utenti", type=int, default=20)
    ap.add_argument("--max-per-caso", type=int, default=3)
    ap.add_argument("--trakt-dir", default="/tmp/trakt_banco")
    ap.add_argument("--solo-tassonomia", action="store_true")
    ap.add_argument(
        "--compatto",
        action="store_true",
        help="una riga per scaffale: utente|medium|fonte|nome|semi|titoli (per i diff PRIMA/DOPO)",
    )
    args = ap.parse_args(argv)

    eng = B.Engine.carica_transizione(os.environ.get("YACA_TRANSIZIONE_PATH"))
    W = I.carica_matrice_affinita(os.environ.get("YACA_VICINI_PATH"))
    keys, row_of, _n, _is_tv = K.titoli()
    metadati = K.metadati()

    def _tit(key: str) -> str:
        r = row_of.get(str(key), -1)
        if r is None or int(r) < 0:
            return str(key)
        try:
            return str(metadati["TIT"][int(r)])
        except Exception:
            return str(key)

    casi = [c for c in B._casi(args.utenti * 2, args.trakt_dir) if c.split == "dev"]
    pos = B._imposta_parametri(0.50, 1.0, 1, 0.0, True)
    try:
        for c in casi:
            semi = [
                {"key": keys[r], "plays": float(p), "tipo": "watched"}
                for r, p in zip(c.righe_semi, c.plays_semi)
            ]
            shelves = I.scaffali(
                eng, semi, n=B.RIGHE_DEFAULT, medium=c.med, W_aff=W,
                cap=B.PER_RIGA_DEFAULT, esclusi=[s["key"] for s in semi],
                cand_cap=B.PER_RIGA_DEFAULT,
            )
            righe = [
                sh for sh in shelves
                if str(sh.nome_fonte) in ("keyword", "tassonomia")
                and not (args.solo_tassonomia and str(sh.nome_fonte) != "tassonomia")
            ]
            if not righe:
                continue
            print(f"\n[{c.utente} · {c.med} · {len(semi)} semi]")
            for sh in righe[: args.max_per_caso]:
                semi_tit = [
                    _tit(keys[int(c.righe_semi[i])])[:26]
                    for i in (getattr(sh, "_core_seeds_indices", None) or sh.seeds_indices or ())[:3]
                    if i < len(c.righe_semi)
                ]
                titoli = [
                    _tit(str(t.get("key", "")))[:30] for t in (sh.titoli or [])[:4]
                ]
                if args.compatto:
                    print(
                        f"{c.utente}|{c.med}|{sh.nome_fonte}|{sh.nome}|{', '.join(semi_tit)}"
                        f"|{', '.join(titoli)}",
                        flush=True,
                    )
                    continue
                print(
                    f"  [{str(sh.nome_fonte):10s} {sh.confidenza:.2f}] {sh.nome[:34]:34s}\n"
                    f"      semi: {', '.join(semi_tit)}\n"
                    f"      riga: {', '.join(titoli)}",
                    flush=True,
                )
    finally:
        B._ripristina_parametri(pos)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
