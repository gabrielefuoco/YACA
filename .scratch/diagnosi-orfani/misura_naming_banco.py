"""misura_naming_banco.py — i QUATTRO numeri del naming sul banco, senza il resto della griglia.

PERCHE' ESISTE (E40). Il banco v2 misura tutto (griglia + 3 controlli negativi + slice + blind A/B):
mezz'ora per configurazione. Il naming non tocca i TITOLI delle righe, quindi per misurare un
cambiamento di naming bastano `named_cluster_rate`, `dup%`, `rec320` e `ndcg_2d` sulla ricetta di
produzione (`0.50 / cap+residui`, la stessa del banco) e sugli stessi casi dev — che qui si
ottengono da `bench_scaffali_v2._casi` con la stessa semina, quindi sono gli STESSI casi del banco.

Si appoggia alle funzioni del banco (`_esegui_ricetta`, `_aggrega_valutazioni`) per non
reimplementare nessuna metrica: stesse righe, stesse coesioni, stessi indici.

Stampa anche l'IMPRONTA DEI TITOLI serviti (sha1 dei titoli per riga, nell'ordine servito): se
l'impronta e' identica fra PRIMA e DOPO, `rec320`/`ndcg_2d` possono cambiare solo per l'ordine
delle RIGHE (il naming sposta le righe nominate davanti), non per un titolo spostato.

COME SI ESEGUE (container yaca-bench):
    PYTHONPATH=/tmp/diag2:/app/services python .scratch/diagnosi-orfani/misura_naming_banco.py \
        --utenti 100 --split dev [--out /tmp/banco.json]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time

sys.path.insert(0, "/app/services")
sys.path.insert(0, os.environ.get("DIAG_CODE", "/tmp/diag2"))

import numpy as np  # noqa: E402

import graph.interessi as I  # noqa: E402
import graph.parametri as P  # noqa: E402
from graph import canon as K  # noqa: E402
from graph.runtime import bench_scaffali_v2 as B  # noqa: E402
from graph.runtime import metro as M  # noqa: E402

CFG_PROD = (0.50, 1.0, 1, 0.0, True, "cap + residui + rarita 0.50")


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--utenti", type=int, default=100)
    ap.add_argument("--split", default="dev", choices=("all", "dev", "test"))
    ap.add_argument("--posti", type=int, default=B.POSTI_DEFAULT)
    ap.add_argument("--righe", type=int, default=B.RIGHE_DEFAULT)
    ap.add_argument("--per-riga", type=int, default=B.PER_RIGA_DEFAULT)
    ap.add_argument("--trakt-dir", default="/tmp/trakt_banco")
    ap.add_argument("--out", default="")
    ap.add_argument(
        "--mostra",
        type=int,
        default=0,
        help="stampa le prime N righe NON-fallback di ogni caso (QA dei nomi nuovi)",
    )
    args = ap.parse_args(argv)

    t0 = time.time()
    eng = B.Engine.carica_transizione(os.environ.get("YACA_TRANSIZIONE_PATH"))
    W = I.carica_matrice_affinita(os.environ.get("YACA_VICINI_PATH"))
    keys, row_of, _n, is_tv = K.titoli()
    meta = K.metadati()
    VOT = np.asarray(meta["VOT"], dtype=np.float64)
    ANNO = np.asarray(meta["ANNO"], dtype=np.float64)
    COLL = meta.get("COLL")
    fasce = K.fasce(VOT)
    si_age = B.rarita_corretta_per_eta(VOT, ANNO, is_tv)
    X_kw_norm = B._carica_X_kw_norm()

    casi = B._casi(args.utenti * 2, args.trakt_dir)
    casi_run = [c for c in casi if c.split == args.split] if args.split != "all" else list(casi)
    print(f"casi {len(casi_run)} (split={args.split}) · metrica {P.CLUSTERING_METRICA}", flush=True)

    items, cohs, sizes, namings, membri, qualita = B._esegui_ricetta(
        eng, W, keys, row_of, casi_run, None,
        CFG_PROD[0], CFG_PROD[1], CFG_PROD[2], CFG_PROD[3], CFG_PROD[4],
        args.righe, args.per_riga,
    )
    m, _ = B._aggrega_valutazioni(
        CFG_PROD[5], casi_run, items, cohs, fasce, si_age, COLL,
        args.righe, args.per_riga, args.posti,
        X_kw_norm=X_kw_norm, naming_per_caso=namings, qualita_per_caso=qualita,
    )

    # Impronta dei titoli serviti: prova che il naming non tocca la composizione delle righe.
    # `ordine` include l'ordine delle righe (il naming sposta davanti le righe con un nome vero);
    # `insieme` non lo include: se `insieme` e' uguale fra PRIMA e DOPO, i titoli serviti sono gli
    # stessi e cambia solo l'ORDINE delle righe.
    h_ord = hashlib.sha1()
    h_ins = hashlib.sha1()
    for per_caso in items:
        righe_caso = [
            tuple(int(x) for x in riga[: args.per_riga]) for riga in per_caso[: args.righe]
        ]
        for riga in righe_caso:
            h_ord.update(",".join(str(x) for x in riga).encode())
            h_ord.update(b"|")
        for riga in sorted(righe_caso):
            h_ins.update(",".join(str(x) for x in riga).encode())
            h_ins.update(b"|")

    out = {
        "config": CFG_PROD[5],
        "metrica": P.CLUSTERING_METRICA,
        "n_casi": len(casi_run),
        "named_cluster_rate": m.named_cluster_rate,
        "name_dup_rate": m.name_dup_rate,
        "pct_kw": round(m.pct_kw, 1),
        "pct_tax": round(m.pct_tax, 1),
        "pct_fallback": round(m.pct_fallback, 1),
        "recall_320": m.recall_320,
        "ndcg_2d": m.ndcg_2d,
        "singleton_row_rate": m.singleton_row_rate,
        "cluster_seed_coverage": m.cluster_seed_coverage,
        "mean_seeds_per_cluster": m.mean_seeds_per_cluster,
        "n_shelves": m.n_shelves,
        "impronta_titoli": h_ord.hexdigest()[:16],
        "impronta_titoli_insieme": h_ins.hexdigest()[:16],
        "wall_s": round(time.time() - t0, 1),
    }
    print(
        f"\n{CFG_PROD[5]}\n"
        f"  named_cluster_rate {out['named_cluster_rate']:.1f}% · dup {out['name_dup_rate']:.1f}% "
        f"(kw {out['pct_kw']}% / tax {out['pct_tax']}% / fallback {out['pct_fallback']}%)\n"
        f"  rec320 {out['recall_320']:.2f} · ndcg_2d {out['ndcg_2d']:.4f} · "
        f"righe/caso {out['n_shelves']:.2f}\n"
        f"  sing {out['singleton_row_rate']:.1f}% · cov {out['cluster_seed_coverage']:.1f}% · "
        f"semi/cl {out['mean_seeds_per_cluster']:.2f}\n"
        f"  impronta titoli ordine {out['impronta_titoli']} · insieme {out['impronta_titoli_insieme']} "
        f"· {out['wall_s']}s",
        flush=True,
    )
    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            json.dump(out, f, indent=1, ensure_ascii=False)
        print(f"scritto {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
