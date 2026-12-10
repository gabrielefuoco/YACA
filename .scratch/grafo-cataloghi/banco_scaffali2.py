"""Seconda griglia: isolare CAP, RARITA' e QUALITA' a livello di riga. Profilo a 0 (misurato peggiore)."""
import glob, json, os, sys, time
import numpy as np
sys.path.insert(0, '/app/services')
from graph import canon as K
from graph import parametri as P
import graph.interessi as I
from graph.runtime.engine import Engine
import pathlib

UTENTI = int(os.environ.get('UTENTI', '100'))
POSTI, RIGHE, PER_RIGA = 320, 16, 20
eng = Engine.carica_transizione(os.environ['YACA_TRANSIZIONE_PATH'])
W = I.carica_matrice_affinita(os.environ['YACA_VICINI_PATH'])
keys, row_of, N, is_tv = K.titoli()
m = K.metadati(); VOT = np.asarray(m['VOT'], float); COLL = m.get('COLL')
SOGLIA_TESTA = float(np.quantile(VOT[VOT > 0], 0.95))
K.TK = pathlib.Path(os.environ.get('TRAKT_DIR', '/app/.cache/trakt/users'))

files = sorted(glob.glob(str(K.TK) + '/show-*.json'))
np.random.default_rng(20261208).shuffle(files)
casi = []
for f in files:
    u = os.path.basename(f)[len('show-'):-len('.json')]
    ch, righe, plays, eta = K.storia_trakt(u, ordine='cronologico')
    if len(righe) < int(P.BANCO_MIN_TITOLI):
        continue
    for med in ('movie', 'series'):
        maschera = is_tv if med == 'series' else ~is_tv
        idx = np.flatnonzero(maschera[righe])
        if len(idx) < 4: continue
        taglio = int(len(idx) * float(P.TAGLIO_TEMPORALE))
        if taglio < 2 or len(idx) - taglio < 2: continue
        casi.append(([int(righe[i]) for i in idx[:taglio]],
                     [float(plays[i]) for i in idx[:taglio]],
                     np.unique(np.array([int(righe[i]) for i in idx[taglio:]], dtype=np.int64)), med))
    if len(casi) >= UTENTI * 2: break
print(f'casi: {len(casi)}')

def misura(gamma, delta, saga, nome):
    P.RARITA_GAMMA = gamma; P.RARITA_QUALITA_DELTA = delta
    P.DIVERSITA_SAGA_MAX = saga; P.DIVERSITA_REGISTRA_MAX = 2; P.DIVERSITA_REGISTA_MAX = 2
    P.PROFILO_PESO = 0.0; P.PROFILO_GATE = 200; P.RESIDUI_MAX_RIGHE = 6
    presi = tot = testa = pieni = 0; righe_servite = []; saga20 = []; distinti = set()
    for righe_semi, plays_semi, oro, med in casi:
        semi = [{'key': keys[r], 'plays': float(p), 'tipo': 'watched'} for r, p in zip(righe_semi, plays_semi)]
        shelves = I.scaffali(eng, semi, n=RIGHE, medium=med, W_aff=W, cap=PER_RIGA,
                             esclusi=[keys[r] for r in righe_semi], cand_cap=PER_RIGA)
        righe_servite.append(len(shelves))
        serviti = []
        for sh in shelves:
            serviti.extend(int(row_of[k['key']]) for k in sh.titoli if k['key'] in row_of)
        serviti = serviti[:POSTI]
        tot += len(oro); presi += int(np.isin(oro, serviti).sum())
        if serviti:
            arr = np.array(serviti); pieni += len(arr)
            testa += int((VOT[arr] >= SOGLIA_TESTA).sum()); distinti.update(arr.tolist())
            for sh in shelves:
                idx20 = [row_of[k['key']] for k in sh.titoli[:20] if k['key'] in row_of]
                if idx20 and COLL is not None:
                    cc = COLL[idx20].astype(int); cc = cc[cc > 0]
                    saga20.append(int(np.bincount(cc).max()) if len(cc) else 0)
    print(f'%-26s rec %5.2f%% | testa %3.0f%% | righe %4.1f | posti %4.0f | saghe20 p90 %2.0f max %3d'
          % (nome, 100*presi/max(tot,1), 100*testa/max(pieni,1), np.mean(righe_servite),
             pieni/max(len(casi),1), np.percentile(saga20,90) if saga20 else 0, max(saga20) if saga20 else 0), flush=True)
    return {'nome': nome, 'rec': 100*presi/max(tot,1), 'testa': 100*testa/max(pieni,1), 'saghe_max': max(saga20) if saga20 else 0}

print('\n-- tutti con passata residua attiva, profilo 0 --')
r = []
r.append(misura(0.0, 0.0, 1, 'cap only (no rarita)'))
r.append(misura(0.50, 1.0, 1, 'gamma 0.50 delta 1.0'))
r.append(misura(0.75, 0.5, 1, 'gamma 0.75 delta 0.5'))
r.append(misura(0.75, 1.0, 1, 'gamma 0.75 delta 1.0'))
json.dump(r, open('/out/banco2.json','w'), indent=1)
