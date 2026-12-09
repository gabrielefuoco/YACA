"""bench_scaffali.py — il banco degli SCAFFALI: misura le RIGHE servite, non la camminata.

PERCHÉ ESISTE.
Il repo aveva un banco per la *camminata* (`measure/pesi.py`, `alfa.py`, `freddo.py`, `equilibrio.py`,
archiviati con la V10; oggi `bench.py` copre memoria e latenza). Nessuno però misurava **le righe**, cioè
quello che il prodotto serve. Conseguenza: ogni scelta che vive a livello di riga — passata residua, cap
anti-monopolio, blend di profilo, rarita' nel punteggio — era infalsificabile, e i parametri che la
governano restavano `DICHIARATO` o `INVENTATO` in `parametri.py`.

Questo banco chiude il buco. La prima volta che è stato eseguito ha bocciato due parametri su tre
(`PROFILO_PESO` 0,30 → 0 e `RARITA_GAMMA` 0,75 → 0,50), quindi non è cerimonia: è il motivo per cui
quei due numeri oggi hanno accanto una misura.

PROTOCOLLO (lo stesso del banco della camminata, dove possibile):
  · utenti Trakt da `.cache/trakt/users` (montabile con `TRAKT_DIR`), split TEMPORALE 70/30
    (`TAGLIO_TEMPORALE`, `BANCO_MIN_TITOLI`);
  · per MEDIUM, come fa la produzione: semi film → `scaffali(medium='movie')`, semi serie → `'series'`;
  · i semi sono il passato; l'oro è il futuro e resta CANDIDATO (`esclusi` = solo i semi);
  · si chiama `interessi.scaffali`, cioè il percorso servito vero, non una sua imitazione.

LA TRAPPOLA CHE QUESTO BANCO EVITA.
La passata residua aggiunge righe, e più righe = più posti = più recall **senza che nulla sia migliorato**.
Per questo il confronto è a parità di POSTI: ogni configurazione è misurata sui primi `POSTI` titoli
serviti (default 16 righe × 20 = 320) e chi ne serve meno viene penalizzato — che è la verità, non un
artefatto. La densità marginale delle righe residue si legge dal rapporto fra posti e recall.

LIMITE DICHIARATO.
I file Trakt non portano loved/liked: nel banco TUTTI i semi sono `watched`, quindi l'effetto di
`PESO_TIPO` non è misurabile qui. È un difetto noto del banco, non un effetto nascosto.

USO (dall'host, con l'immagine del grafo e gli artefatti montati read-only):

  docker run --rm -e YACA_TRANSIZIONE_PATH=... -e YACA_VICINI_PATH=... \\
    -e TRAKT_DIR=/trakt -v .cache/trakt/users:/trakt:ro \\
    -v /srv/yaca/services/graph/data:/app/services/graph/data:ro \\
    ghcr.io/gabrielefuoco/yaca-graph:latest python -m graph.runtime.bench_scaffali

L'ambiente regola la griglia: `UTENTI`, `POSTI`, `RIGHE`, `PER_RIGA`, `TRAKT_DIR`.
"""
from __future__ import annotations

import glob
import json
import os
import time
from pathlib import Path

import numpy as np

from graph import canon as K
from graph import parametri as P
import graph.interessi as I
from graph.runtime.engine import Engine

UTENTI = int(os.environ.get("UTENTI", "100"))
POSTI = int(os.environ.get("POSTI", "320"))
RIGHE = int(os.environ.get("RIGHE", "16"))
PER_RIGA = int(os.environ.get("PER_RIGA", "20"))
TRATKT_DIR = os.environ.get("TRAKT_DIR", str(Path.cwd() / ".cache" / "trakt" / "users"))

# Le configurazioni da confrontare: (gamma, delta, saga_max, profilo_peso, residui, etichetta).
# Il default è la GRIGLIA CHE HA DECISO I PARAMETRI, e va letta come una progressione: prima cosa
# aggiunge ogni leva, poi il prezzo.
GRIGLIA = (
    (0.0, 0.0, 0, 0.0, False, "riferimento: tutto spento"),
    (0.0, 0.0, 1, 0.0, False, "solo cap anti-saga"),
    (0.0, 0.0, 1, 0.0, True, "cap + passata residua"),
    (0.50, 1.0, 1, 0.0, True, "cap + residui + rarita 0.50"),
    (0.75, 1.0, 1, 0.0, True, "cap + residui + rarita 0.75"),
    (0.50, 1.0, 1, 0.15, True, "+ profilo 0.15"),
    (0.50, 1.0, 1, 0.30, True, "+ profilo 0.30"),
)


def _casi(casi_max: int) -> list[tuple[list[int], list[float], np.ndarray, str]]:
    """Le osservazioni del banco: (righe seme, plays, oro, medium), split temporale per medium."""
    K.TK = Path(TRATKT_DIR)
    files = sorted(glob.glob(str(K.TK / "show-*.json")))
    if not files:
        raise SystemExit(f"nessun file Trakt in {K.TK}: montarlo o passare TRAKT_DIR")
    np.random.default_rng(20261208).shuffle(files)
    _, _, _, is_tv = K.titoli()
    casi = []
    for f in files:
        utente = os.path.basename(f)[len("show-"):-len(".json")]
        _, righe, plays, _ = K.storia_trakt(utente, ordine="cronologico")
        if len(righe) < int(P.BANCO_MIN_TITOLI):
            continue
        for med in ("movie", "series"):
            idx = np.flatnonzero((is_tv if med == "series" else ~is_tv)[righe])
            if len(idx) < 4:
                continue
            taglio = int(len(idx) * float(P.TAGLIO_TEMPORALE))
            if taglio < 2 or len(idx) - taglio < 2:
                continue
            casi.append((
                [int(righe[i]) for i in idx[:taglio]],
                [float(plays[i]) for i in idx[:taglio]],
                np.unique(np.array([int(righe[i]) for i in idx[taglio:]], dtype=np.int64)),
                med,
            ))
        if len(casi) >= casi_max:
            break
    return casi


def _misura(eng, W, keys, row_of, VOT, COLL, casi, gamma, delta, saga, profilo, residui, nome) -> dict:
    """Una configurazione: si impostano i parametri veri e si serve davvero."""
    P.RARITA_GAMMA = gamma
    P.RARITA_QUALITA_DELTA = delta
    P.DIVERSITA_SAGA_MAX = saga
    P.DIVERSITA_REGISTRA_MAX = 2
    P.PROFILO_PESO = profilo
    P.PROFILO_GATE = 200
    P.RESIDUI_MAX_RIGHE = 6 if residui else 0
    soglia_testa = float(np.quantile(VOT[VOT > 0], 0.95))

    presi = tot_oro = testa = pieni = 0
    righe_servite: list[int] = []
    saga20: list[int] = []
    distinti: set[int] = set()
    for righe_semi, plays_semi, oro, med in casi:
        semi = [{"key": keys[r], "plays": float(p), "tipo": "watched"}
                for r, p in zip(righe_semi, plays_semi)]
        shelves = I.scaffali(eng, semi, n=RIGHE, medium=med, W_aff=W, cap=PER_RIGA,
                             esclusi=[keys[r] for r in righe_semi], cand_cap=PER_RIGA)
        righe_servite.append(len(shelves))
        serviti = []
        for sh in shelves:
            serviti.extend(int(row_of[k["key"]]) for k in sh.titoli if k["key"] in row_of)
        serviti = serviti[:POSTI]
        tot_oro += len(oro)
        presi += int(np.isin(oro, serviti).sum())
        if not serviti:
            continue
        arr = np.array(serviti)
        pieni += len(arr)
        testa += int((VOT[arr] >= soglia_testa).sum())
        distinti.update(arr.tolist())
        for sh in shelves:
            idx20 = [row_of[k["key"]] for k in sh.titoli[:20] if k["key"] in row_of]
            if idx20 and COLL is not None:
                cc = COLL[idx20].astype(int)
                cc = cc[cc > 0]
                saga20.append(int(np.bincount(cc).max()) if len(cc) else 0)

    esito = {
        "configurazione": nome,
        "recall": round(100 * presi / max(tot_oro, 1), 2),
        "slot_testa": round(100 * testa / max(pieni, 1), 1),
        "righe": round(float(np.mean(righe_servite)), 1),
        "posti": round(pieni / max(len(casi), 1), 0),
        "saghe_p90": int(np.percentile(saga20, 90)) if saga20 else 0,
        "saghe_max": max(saga20) if saga20 else 0,
        "distinti": len(distinti),
    }
    print("%-36s rec %5.2f%% | testa %3.0f%% | righe %4.1f | posti %4.0f | "
          "saghe p90 %2d max %3d | distinti %5d"
          % (nome, esito["recall"], esito["slot_testa"], esito["righe"], esito["posti"],
             esito["saghe_p90"], esito["saghe_max"], esito["distinti"]), flush=True)
    return esito


def main() -> int:
    t0 = time.time()
    eng = Engine.carica_transizione(os.environ.get("YACA_TRANSIZIONE_PATH"))
    W = I.carica_matrice_affinita(os.environ.get("YACA_VICINI_PATH"))
    keys, row_of, n, _ = K.titoli()
    meta = K.metadati()
    VOT = np.asarray(meta["VOT"], float)
    COLL = meta.get("COLL")
    casi = _casi(UTENTI * 2)
    print(f"canone {n} · casi (utente x medium) {len(casi)} · posti per caso {POSTI} "
          f"({RIGHE} righe x {PER_RIGA}) · preparato in {time.time()-t0:.1f}s\n", flush=True)

    esiti = [_misura(eng, W, keys, row_of, VOT, COLL, casi, *cfg[:5], cfg[5]) for cfg in GRIGLIA]
    fuori = os.environ.get("BENCH_OUT")
    if fuori:
        Path(fuori).write_text(json.dumps(esiti, indent=1), encoding="utf-8")
        print(f"\nscritto {fuori}")
    print(f"totale {time.time()-t0:.0f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
