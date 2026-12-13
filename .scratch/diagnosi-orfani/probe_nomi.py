"""probe_nomi.py — perche' una riga resta senza nome? La radiografia delle due regole.

PERCHE' ESISTE (E40). Quando una riga con contenuto tematico resta sul fallback «Perché hai visto
X» bisogna sapere QUALE cancello l'ha fermata: la copertura, il lift stratificato, il p-value, il
fatto che la keyword non sia nella mappa curata, o la Regola 2 (Bonferroni / margine / confidenza).

Stampa, per ogni riga servita con >= 2 semi e nome di fallback:
  · tutte le keyword condivise dai primi 8 titoli serviti con cnt, copertura, in_mappa,
    presenza nei semi, mu atteso per fascia, lift, p_value e l'esito dei cancelli della Regola 1;
  · per la Regola 2, per ogni voce della tassonomia: copertura semi/titoli, p-value per fonte e
    combinato (Fisher), e quale cancello ha fermato la voce.

COME SI ESEGUE (container yaca-bench, codice della worktree in /tmp/diag2):
    PYTHONPATH=/tmp/diag2:/app/services python .scratch/diagnosi-orfani/probe_nomi.py
"""
from __future__ import annotations

import math
import os
import sys
from collections import Counter
from typing import Any

sys.path.insert(0, "/app/services")
sys.path.insert(0, os.environ.get("DIAG_CODE", "/tmp/diag2"))

from scipy.stats import binom, chi2  # noqa: E402

import graph.interessi as I  # noqa: E402
import graph.tassonomia as T  # noqa: E402
from graph import canon as K  # noqa: E402
from graph.etichette_kw import ETICHETTE_KW, STRUCTURAL_KEYWORDS  # noqa: E402
from graph.runtime import bench_scaffali_v2 as B  # noqa: E402
from graph.runtime.engine import Engine  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from nomi_righe import SEMI_PROD, semi_fedeli  # noqa: E402


def _mu(kw: str, fasce: list[int], medium: str, bg: dict, idf: dict) -> float:
    tot = 0.0
    for f in fasce:
        if (kw, medium, int(f)) in bg:
            tot += bg[(kw, medium, int(f))]
        elif kw in idf:
            tot += min(0.5, max(1e-4, math.exp(-float(idf[kw]))))
        else:
            tot += 0.15
    return tot


def radiografia_riga(
    titoli_kws: list[set[str]],
    titoli_fasce: list[int],
    seed_kws: list[set[str]],
    medium: str,
    entries: list[Any],
    priors: dict,
    idf: dict,
    bg: dict,
) -> None:
    n_tit = len(titoli_kws)
    seed_union = {k for s in seed_kws for k in s}
    cnt: Counter[str] = Counter()
    for kws in titoli_kws:
        for kw in kws:
            cnt[kw] += 1
    print(f"    REGOLA 1 · n_titoli={n_tit} · fasce={titoli_fasce}")
    for kw, c in cnt.most_common(8):
        mu = _mu(kw, titoli_fasce, medium, bg, idf)
        p_eff = min(max(mu / max(n_tit, 1), 1e-4), 0.999)
        lift = c / max(mu, 0.05)
        pval = float(binom.sf(c - 1, n_tit, p_eff))
        cancelli = []
        if kw in STRUCTURAL_KEYWORDS:
            cancelli.append("STRUTTURALE")
        if kw not in ETICHETTE_KW:
            cancelli.append("fuori-mappa")
        if c < 3:
            cancelli.append("cnt<3")
        if lift < 2.5:
            cancelli.append(f"lift<2.5({lift:.2f})")
        if pval > 0.01:
            cancelli.append(f"p>{pval:.3f}")
        print(
            f"      {kw[:38]:38s} cnt={c} cov={c / n_tit:.0%} in_semi={kw in seed_union!s:5s} "
            f"mu={mu:.2f} lift={lift:.2f} p={pval:.4f} -> {'OK' if not cancelli else ','.join(cancelli)}"
        )
    m = len(seed_kws)
    print(f"    REGOLA 2 · m_semi={m} · t_titoli={n_tit}")
    p_thresh = 0.05 / max(len(entries), 1)
    for e in entries:
        if not e.keywords:
            continue
        e_kws = set(e.keywords)
        ms = sum(1 for kws in seed_kws if kws & e_kws)
        mt = sum(1 for kws in titoli_kws if kws & e_kws)
        p0 = float(priors.get((e.nome, medium), 0.02)) if priors else 0.02
        pv = []
        if m >= 2 and ms >= 2:
            pv.append(float(binom.sf(ms - 1, m, p0)))
        if n_tit >= 2 and mt >= 2:
            pv.append(float(binom.sf(mt - 1, n_tit, p0)))
        if not pv:
            continue
        if len(pv) == 2:
            stat = -2.0 * sum(math.log(max(p, 1e-300)) for p in pv)
            pc = float(chi2.sf(stat, 4))
        else:
            pc = pv[0]
        conf = 1.0 - min(1.0, pc * max(len(entries), 1))
        esito = "OK" if pc <= p_thresh and conf >= 0.80 else (
            f"p>{p_thresh:.4f}" if pc > p_thresh else f"conf<0.80({conf:.2f})"
        )
        print(
            f"      {e.nome[:34]:34s} semi={ms}/{m} titoli={mt}/{n_tit} p0={p0:.3f} "
            f"p={'+'.join(f'{x:.2e}' for x in pv)} comb={pc:.2e} -> {esito}"
        )


def main() -> int:
    eng = Engine.carica_transizione(os.environ.get("YACA_TRANSIZIONE_PATH"))
    W = I.carica_matrice_affinita(os.environ.get("YACA_VICINI_PATH"))
    keys, row_of, _n, _is_tv = K.titoli()
    metadati = K.metadati()
    kw_tuple = I._carica_tfidf_keywords()
    kw_names, X_kw = kw_tuple if kw_tuple is not None else ([], None)
    entries = list(T.TASSONOMIA_36)
    idf, priors, bg = T._ottieni_stats_canon(entries)
    n_top = int(os.environ.get("NAMING_KW_TOP_TITOLI", "8"))

    pos_base = B._imposta_parametri(0.50, 1.0, 1, 0.0, True)
    try:
        for med in ("movie", "series"):
            semi = semi_fedeli(med)
            shelves = I.scaffali(
                eng, semi, n=B.RIGHE_DEFAULT, medium=med, W_aff=W,
                cap=B.PER_RIGA_DEFAULT, esclusi=[s["key"] for s in semi],
                cand_cap=B.PER_RIGA_DEFAULT,
            )
            for sh in shelves:
                if str(sh.nome_fonte) != "perche_hai_visto":
                    continue
                semi_riga = [semi[i]["key"] for i in (sh.seeds_indices or []) if i < len(semi)]
                titoli_kws, titoli_fasce = [], []
                for t in (sh.titoli or [])[:n_top]:
                    r = eng.row_of.get(str(t.get("key", "")), -1)
                    if r is not None and 0 <= int(r) < eng.n:
                        titoli_kws.append(I._get_member_kws(int(r), kw_names, X_kw))
                        titoli_fasce.append(int(eng.fasce[int(r)]) if getattr(eng, "fasce", None) is not None else 1)
                seed_kws = []
                for k in semi_riga:
                    r = eng.row_of.get(k, -1)
                    if r is not None and 0 <= int(r) < eng.n:
                        seed_kws.append(I._get_member_kws(int(r), kw_names, X_kw))
                print(
                    f"\n[{med}] semi={len(semi_riga)} · {sh.nome}\n"
                    f"    semi: {', '.join(str(metadati['TIT'][eng.row_of[k]]) for k in semi_riga[:4] if k in eng.row_of)}"
                )
                radiografia_riga(titoli_kws, titoli_fasce, seed_kws, med, entries, priors, idf, bg)
    finally:
        B._ripristina_parametri(pos_base)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
