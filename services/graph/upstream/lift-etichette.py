"""lift-etichette.py — produce `graph/data/lift-etichette.json`: quanto un tag DESCRIVE una riga.

PERCHE' ESISTE (ticket 22, esteso dal ticket 25). Un nome come «Anni Quaranta» su *Norimberga
2025* non e' falso: e' un tag **incidentale**. Misurato sul grafo dei vicini, `1940s` e' portato da
titoli i cui vicini NON portano `1940s` piu' spesso della media, mentre `isekai` lo e' quasi sempre.
Il lift di quartiere dice esattamente questo:

    lift(k) = P(un vicino porta k | il titolo porta k) / P(porta k)
            = mean_{i: k in i} ( |N(i) ∩ K| / deg(i) ) / ( n_k / N )

dove `N(i)` sono i top-100 vicini non potati (`data/v46-vicini100/vicini-top100.npz`), `K` l'insieme
dei titoli che portano `k` e `n_k / N` la frequenza di `k` nel canone.

**QUATTRO STRATI (ticket 25).** Il lift globale mescola quattro popolazioni disgiunte —
`(movie|series) x (anime|live)` — che il grafo non collega fra loro: `magic` sta a 3,5x globale
perche' unisce *Harry Potter* (film live), *Magi* (serie anime) e *Totoro* (film anime). Dentro lo
strato giusto sale; `1940s` resta basso in **tutti e quattro**. Qui si misura

    Lift(k | m) = mean_{i in K ∩ m} ( |N(i) ∩ K ∩ m| / |N(i) ∩ m| ) / ( n_k / N )

per ognuno dei quattro strati (numeratore condizionato allo strato, denominatore = densita' del
catalogo: vedi `calcola_lift_strati` per il perche' misurato), e si salva anche la **prevalenza**
del predicato nello strato (serve all'arricchimento locale del cancello). Il valore **globale resta
come fallback dichiarato**.

IL PESO NON E' BINARIO (e non e' una scelta): `X_kw` e' la matrice tf-idf del modulo, e la colonna
della keyword e' quella. Con la colonna binarizzata tutti i lift salgono di 4-7x (`new york city`
5,46 invece di 1,05) perche' si sommano presenze invece di pesi, e un tag raro sembra descrittivo
solo perche' e' raro. I valori di riferimento del ticket (1,05 · 1,63 · 2,56 · 3,35 · 6,49 · 17,04 ·
44,05) si riproducono con la colonna tf-idf.

Uso (dalla radice del repo):

    py -3 services/graph/upstream/lift-etichette.py            # ~3 min (4 strati)
    py -3 services/graph/upstream/lift-etichette.py --prova    # verifica i 20 tag di riferimento

Scrive `data/lift-etichette.json`: un payload con, per OGNI etichetta della mappa e OGNI voce di
tassonomia, `lift` (globale, fallback), `lift_strato` (i quattro strati), `prevalenza` (per
strato), la `prova` (la keyword che lo da') e il `tipo`. Il `manifest` porta il sha256 del payload,
i conteggi, gli strati e la formula.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import sys
import time

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "services"))

from graph import canon as K  # noqa: E402
from graph.etichette_kw import ETICHETTE_KW  # noqa: E402
from graph.interessi import _carica_tfidf_keywords, carica_matrice_affinita  # noqa: E402
from graph.tassonomia import TASSONOMIA_36  # noqa: E402

DATA = pathlib.Path(__file__).resolve().parents[1] / "data"
USCITA = DATA / "lift-etichette.json"
VERSIONE = 2
STRATI: tuple[str, ...] = ("movie_live", "movie_anime", "series_live", "series_anime")

# I valori di riferimento del ticket 22: se lo script non li riproduce (+-5%) ha sbagliato formula.
RIFERIMENTO: dict[str, float] = {
    "new york city": 1.05, "1970s": 1.63, "1960s": 1.88, "1980s": 2.33, "anime": 2.56,
    "based on manga": 3.35, "1940s": 3.44, "time travel": 5.58, "martial arts": 5.98,
    "neo-noir": 6.49, "superhero": 7.56, "christmas": 7.65, "halloween": 8.59,
    "dark fantasy": 8.93, "zombie": 14.85, "documentary": 17.04, "madrid, spain": 40.17,
    "ireland": 41.96, "vietnam war": 41.04, "isekai": 44.05,
}


def maschere_strati() -> dict[str, np.ndarray]:
    """Le quattro maschere `(movie|series) x (anime|live)` sul canone (righe allineate a `X_kw`).

    `is_tv` viene da `canon.titoli()` (la stessa chiave che da' `row_of`), `ANIME` dal sidecar
    metadati. La stessa definizione la usa `tassonomia.strato_di` a runtime.
    """
    _keys, _row_of, N, is_tv = K.titoli()
    an = np.asarray(K.metadati()["ANIME"]).astype(bool)
    tv = np.asarray(is_tv).astype(bool)
    assert len(an) == N and len(tv) == N, (len(an), len(tv), N)
    return {
        "movie_live": (~tv) & (~an),
        "movie_anime": (~tv) & an,
        "series_live": tv & (~an),
        "series_anime": tv & an,
    }


def calcola_lift(
    kw_names: list[str], X, W_bin, deg: np.ndarray,
) -> dict[str, float]:
    """`keyword -> lift` GLOBALE per tutte le keyword del vocabolario che compaiono almeno due volte."""
    N = W_bin.shape[0]
    out: dict[str, float] = {}
    for c, nome in enumerate(kw_names):
        col = X[:, c]
        x = np.asarray(col.todense()).ravel().astype(np.float64)
        mask = x > 0
        n_tag = int(mask.sum())
        if n_tag < 2:
            continue
        s = W_bin @ x
        out[str(nome)] = float((s[mask] / np.maximum(deg[mask], 1.0)).mean() / (n_tag / N))
    return out


def calcola_lift_strati(
    kw_names: list[str], X, W_csc, strati: dict[str, np.ndarray],
) -> dict[str, dict[str, float]]:
    """`strato -> keyword -> lift`, con la formula ristretta allo strato (ticket 25).

    Per ogni strato `m` si costruisce `W_m = W[:, m]` (le colonne sono i vicini DENTRO lo strato) e
    `deg_m[i] = |N(i) ∩ m|`: il NUMERATORE e' condizionato allo strato (quanti vicini DENTRO lo
    stesso strato portano k), il DENOMINATORE e' la densita' del catalogo `n_k / N`.

        lift_strato(k | m) = mean_{i in K∩m} ( |N(i)∩K∩m| / |N(i)∩m| ) / ( n_k / N )

    PERCHE' il denominatore e' quello GLOBALE (e non `|K∩m|/|m|`): misurato. Con `|K∩m|/|m|` il
    lift condizionato crolla in ogni strato OMOGENEO (dentro le serie anime `magic` e' portato dal
    14% del catalogo: il rapporto scende a 0,51) e sul banco del giro 5 promuove **199 nomi su 323**
    invece di 312 — cancella il naming anime. Con la densita' del catalogo il numero risponde alla
    domanda giusta («chi porta k ha vicini che lo portano piu' spesso di un titolo qualunque?») e
    sale dove lo strato lo sostiene: `magic` 5,4 nelle serie anime, `romance` 6,7, `dark fantasy`
    13,1. I decenni restano fuori in tutti e quattro (0,0-3,3). Il costo totale e' quello del lift
    globale: le colonne dei quattro strati sono una partizione.
    """
    N = W_csc.shape[0]
    prep: dict[str, tuple[np.ndarray, object, np.ndarray, int]] = {}
    for nome_s in STRATI:
        idx = np.flatnonzero(strati[nome_s])
        Wm = W_csc[:, idx].tocsr()
        deg_m = np.asarray(Wm.sum(axis=1)).ravel().astype(np.float64)
        prep[nome_s] = (idx, Wm, deg_m, len(idx))

    out: dict[str, dict[str, float]] = {s: {} for s in STRATI}
    for c, nome in enumerate(kw_names):
        x = np.asarray(X[:, c].todense()).ravel().astype(np.float64)
        mask_all = x > 0
        n_tot = int(mask_all.sum())
        if n_tot < 2:
            continue
        dens_glob = n_tot / float(N)          # densita' nel CATALOGO (lo stesso denominatore del globale)
        for nome_s in STRATI:
            idx, Wm, deg_m, Nm = prep[nome_s]
            xs = x[idx]
            mask = xs > 0
            n_tag = int(mask.sum())
            if n_tag < 2:
                continue
            s = Wm @ xs                      # massa dei vicini DENTRO lo strato
            rows_i = idx[mask]
            out[nome_s][str(nome)] = float(
                (s[rows_i] / np.maximum(deg_m[rows_i], 1.0)).mean() / dens_glob
            )
    return out


def _mappa_etichette() -> dict[str, list[str]]:
    """`etichetta -> keyword che la producono` (la mappa curata)."""
    acc: dict[str, list[str]] = {}
    for kw, et in ETICHETTE_KW.items():
        acc.setdefault(str(et), []).append(str(kw))
    return {k: sorted(v) for k, v in acc.items()}


def _prevalenze(kw_names: list[str], Xcsc, strati: dict[str, np.ndarray]) -> dict[str, dict[str, float]]:
    """`keyword -> strato -> quota di titoli dello strato che portano la keyword`."""
    out: dict[str, dict[str, float]] = {}
    Nm = {s: max(int(strati[s].sum()), 1) for s in STRATI}
    for c, nome in enumerate(kw_names):
        lo, hi = Xcsc.indptr[c], Xcsc.indptr[c + 1]
        if hi <= lo:
            continue
        righe = Xcsc.indices[lo:hi]
        rec = {}
        for s in STRATI:
            rec[s] = float(strati[s][righe].sum()) / Nm[s]
        out[str(nome)] = rec
    return out


def _prevalenze_nomi(kw_names: list[str], Xcsc, strati: dict[str, np.ndarray]):
    """Ritorna `kws -> {strato: prevalenza dell'UNIONE delle keyword}` (lo stesso predicato di
    `tassonomia.prova_del_nome`, letto dal nome)."""
    col_of = {str(n): c for c, n in enumerate(kw_names)}
    Nm = {s: max(int(strati[s].sum()), 1) for s in STRATI}

    def uno(kws: list[str]) -> dict[str, float]:
        righe = np.zeros(Xcsc.shape[0], dtype=bool)
        for k in kws:
            c = col_of.get(str(k))
            if c is None:
                continue
            lo, hi = Xcsc.indptr[c], Xcsc.indptr[c + 1]
            righe[Xcsc.indices[lo:hi]] = True
        return {s: float((righe & strati[s]).sum()) / Nm[s] for s in STRATI}

    return uno


def costruisci(
    lift_kw: dict[str, float],
    lift_strati: dict[str, dict[str, float]],
    prev_kw: dict[str, dict[str, float]],
    prev_nome: dict[str, dict[str, float]],
) -> dict[str, dict]:
    """`nome -> {lift, lift_strato, prevalenza, prova, tipo}` per etichette di mappa e voci.

    IL LIFT DI UNA VOCE E' QUELLO DELLA SUA PROVA MIGLIORE (max fra keyword e firma). Un nome e'
    sostenibile se ALMENO UNA delle prove che la voce dichiara e' descrittiva: il massimo e' la
    lettura giusta, perche' la voce vince quando quella prova c'e'. Una voce fatta di soli tag
    incidentali resta bassa, che e' esattamente cio' che il gate deve vedere.
    Per lo STESSO motivo il lift di strato di un nome prende il massimo fra le sue keyword DENTRO
    quello strato (non la stessa prova del globale: in uno strato puo' essere piu' forte l'altra).
    """
    def _voce_record(nome: str, kws: list[str], tipo: str) -> dict | None:
        cand = [(lift_kw[k], k) for k in kws if k in lift_kw]
        if not cand:
            return None
        lift, prova = max(cand)
        rec: dict = {
            "lift": round(float(lift), 4),
            "prova": f"keyword:{prova}",
            "tipo": tipo,
            "lift_strato": {},
            "prevalenza": dict(prev_nome.get(nome) or {}),
        }
        for nome_s in STRATI:
            cs = [(lift_strati[nome_s][k], k) for k in kws if k in lift_strati[nome_s]]
            rec["lift_strato"][nome_s] = round(float(max(cs)[0]), 4) if cs else None
        return rec

    out: dict[str, dict] = {}
    for etichetta, kws in sorted(_mappa_etichette().items()):
        rec = _voce_record(etichetta, kws, "mappa")
        if rec is not None:
            out[etichetta] = rec
    for e in TASSONOMIA_36:
        kws = sorted(set(e.keywords) | set(e.firma or ()))
        rec = _voce_record(e.nome, kws, "tassonomia")
        if rec is None:
            # una voce provata solo da un fatto (regista/studio) non ha un tag da misurare: il suo
            # lift resta assente e il gate non la tocca (un fatto non e' un tag incidentale).
            out.setdefault(e.nome, {"lift": None, "prova": "fatto", "tipo": "tassonomia",
                                    "lift_strato": {}, "prevalenza": {}})
            continue
        prev = out.get(e.nome)
        if prev is not None and prev.get("lift") is not None and float(prev["lift"]) >= rec["lift"]:
            continue
        out[e.nome] = rec
    return out


def main() -> int:
    t0 = time.time()
    kw_names, X = _carica_tfidf_keywords()
    if X is None or kw_names is None:
        print("ERRORE: matrice keyword non disponibile (KW_TFIDF_DIR)", file=sys.stderr)
        return 2
    W = carica_matrice_affinita()
    W_bin = (W > 0).astype(np.float64)
    W_bin.eliminate_zeros()
    deg = np.asarray(W_bin.sum(axis=1)).ravel()
    lift_kw = calcola_lift(list(kw_names), X, W_bin, deg)
    print(f"  globale: {len(lift_kw)} keyword · {time.time() - t0:.1f}s", file=sys.stderr)

    if "--prova" in sys.argv:
        peggio = 0.0
        for tag, atteso in RIFERIMENTO.items():
            got = lift_kw.get(tag)
            if got is None:
                print(f"  MANCA {tag}")
                peggio = 9.9
                continue
            err = abs(got - atteso) / atteso
            peggio = max(peggio, err)
            print(f"  {tag:22s} atteso {atteso:7.2f}  misurato {got:7.2f}  err {100 * err:5.1f}%")
        print(f"  errore massimo {100 * peggio:.1f}% (tolleranza 5%)")
        return 0 if peggio <= 0.05 else 1

    strati = maschere_strati()
    lift_strati = calcola_lift_strati(list(kw_names), X, W_bin.tocsc(), strati)
    print(f"  strati: {[int(m.sum()) for m in strati.values()]} · {time.time() - t0:.1f}s",
          file=sys.stderr)
    Xcsc = X.tocsc()
    prev_kw = _prevalenze(list(kw_names), Xcsc, strati)
    _uno = _prevalenze_nomi(list(kw_names), Xcsc, strati)
    # la prevalenza di un NOME e' quella dell'UNIONE delle sue keyword (lo stesso predicato che
    # `tassonomia.prova_del_nome` legge dal nome)
    prev_nome: dict[str, dict[str, float]] = {}
    for nome, kws in _mappa_etichette().items():
        prev_nome[nome] = _uno(kws)
    for e in TASSONOMIA_36:
        kws = sorted(set(e.keywords) | set(e.firma or ()))
        if kws:
            prev_nome.setdefault(e.nome, _uno(kws))

    nomi = costruisci(lift_kw, lift_strati, prev_kw, prev_nome)
    payload = json.dumps(nomi, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    manifest = {
        "versione": VERSIONE,
        "formula": "lift(k) = mean_{i: k in i} (|N(i) & K| / deg(i)) / (n_k / N)",
        "formula_strato": "lift(k|m) = mean_{i in K&m} (|N(i)&K&m| / |N(i)&m|) / (n_k / N)",
        "strati": list(STRATI),
        "sorgenti": {
            "vicini": "data/v46-vicini100/vicini-top100.npz",
            "keyword": "data/kw-tfidf/tfidf.npz (colonna tf-idf, NON binarizzata)",
        },
        "canone": int(W.shape[0]),
        "archi": int(W_bin.nnz),
        "grado_medio": round(float(deg.mean()), 3),
        "keyword_misurate": len(lift_kw),
        "nomi": len(nomi),
        "sha256_payload": hashlib.sha256(payload.encode("utf-8")).hexdigest(),
    }
    USCITA.write_text(
        json.dumps({"manifest": manifest, "nomi": nomi}, ensure_ascii=False, indent=1, sort_keys=True),
        encoding="utf-8",
    )
    print(f"scritto {USCITA} ({USCITA.stat().st_size} byte) sha256 payload "
          f"{manifest['sha256_payload'][:16]} · {time.time() - t0:.1f}s", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
