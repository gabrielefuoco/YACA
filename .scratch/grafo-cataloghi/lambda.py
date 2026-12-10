"""Quanto profilo puo' entrare in una riga senza cancellarne l'identita'?

Misura: per ogni lambda, la quota di titoli della riga "Animazione d'autore" che sono davvero animazione,
e la quota di "Anime shonen". Poi la stessa cosa sui semi ignorati (contribuiscono?).
"""
import json, os, sys
import numpy as np
sys.path.insert(0, '/app/services')
from graph import canon as K, parametri as P
import graph.interessi as I
from graph.runtime.engine import Engine

payloads = json.load(open('/tmp/payloads.json', encoding='utf-8'))
eng = Engine.carica_transizione(os.environ['YACA_TRANSIZIONE_PATH'])
W = I.carica_matrice_affinita(os.environ['YACA_VICINI_PATH'])
keys, row_of, N, is_tv = K.titoli(); m = K.metadati()
ANIME = m.get('ANIME'); TIT = m['TIT']; VOT = np.asarray(m['VOT'], float)

def quota_anime(titoli, shelf_anime):
    idx = [row_of[t['key']] for t in titoli if t['key'] in row_of]
    if not idx: return 0.0
    return float(np.mean(ANIME[idx])) if ANIME is not None else 0.0

pl = payloads['film']
for lam in (0.0, 0.05, 0.10, 0.15, 0.30):
    P.PROFILO_PESO = lam
    P.RARITA_GAMMA = 0.75; P.RARITA_QUALITA_DELTA = 1.0
    P.DIVERSITA_SAGA_MAX = 1; P.DIVERSITA_REGISTRA_MAX = 2
    P.RESIDUI_MAX_RIGHE = 6
    st, res = S = None, None
    import graph.servizio as SV
    st, res = SV.esegui_scaffali(pl)
    righe = {s['catalog_id']: s for s in res['scaffali']}
    out = []
    for cid, s in righe.items():
        qa = quota_anime(s['titoli'], s.get('anime'))
        out.append(f"{s['nome_display'][:26]:28s} anime={100*qa:3.0f}% voti={np.median([VOT[row_of[t['key']]] for t in s['titoli'] if t['key'] in row_of]):6.0f}")
    print(f"lambda={lam:.2f} righe={len(righe)} | " + " || ".join(out))
