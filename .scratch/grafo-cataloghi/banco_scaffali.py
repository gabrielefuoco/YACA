"""BANCO DEGLI SCAFFALI — misura le RIGHE servite, non la camminata.

Perché esiste. Il banco esistente (`pesi`, `alfa`, `freddo`, `equilibrio`) misura un vettore per utente:
la camminata. Ma il prodotto serve N righe, e tutte le scelte recenti (passata residua, blend di profilo,
cap, rarita') vivono a livello di RIGA. Senza questo banco quei parametri sono infalsificabili.

Protocollo (lo stesso del banco della camminata, dove possibile):
  · 100 utenti Trakt locali, split TEMPORALE 70/30 (TAGLIO_TEMPORALE, BANCO_MIN_TITOLI)
  · per MEDIUM, come fa la produzione: semi film -> scaffali(medium='movie'), semi serie -> series
  · i semi sono il passato; l'oro e' il futuro e resta CANDIDATO (esclusi = solo i semi)
  · si chiama `interessi.scaffali` — il percorso servito vero, non una sua imitazione

LA TRAPPOLA CHE QUESTO BANCO EVITA. La passata residua aggiunge righe, e piu' righe = piu' posti = piu'
recall senza che nulla sia migliorato. Quindi il confronto e' A PARITA' DI POSTI: ogni configurazione
viene misurata sui primi `POSTI` titoli serviti (16 righe x 20 = 320). Chi serve meno posti ha meno
possibilita' e viene penalizzato — che e' la verita', non un artefatto.

Nota dichiarata: i file Trakt non hanno loved/liked, quindi nel banco TUTTI i semi sono `watched`.
L'effetto di PESO_TIPO non e' misurabile qui (e' un difetto noto, non nascosto).
"""
import glob
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, '/app/services')
from graph import canon as K
from graph import parametri as P
import graph.interessi as I
from graph.runtime.engine import Engine

UTENTI = int(os.environ.get('UTENTI', '100'))
POSTI = int(os.environ.get('POSTI', '320'))
RIGHE = int(os.environ.get('RIGHE', '16'))
PER_RIGA = int(os.environ.get('PER_RIGA', '20'))
T0 = time.time()

K.TK = __import__('pathlib').Path(os.environ.get('TRAKT_DIR', '/app/.cache/trakt/users'))
eng = Engine.carica_transizione(os.environ['YACA_TRANSIZIONE_PATH'])
W = I.carica_matrice_affinita(os.environ['YACA_VICINI_PATH'])
keys, row_of, N, is_tv = K.titoli()
m = K.metadati()
VOT = np.asarray(m['VOT'], float)
COLL = m.get('COLL')
NEP = np.asarray(m['NEP'], float)
voti_cat = K.voti()
fas = K.fasce(voti_cat)
sv = np.sort(VOT[VOT > 0])
SOGLIA_TESTA = float(np.quantile(VOT[VOT > 0], 0.95))
print(f'canone {N} · posti per utente {POSTI} ({RIGHE} righe x {PER_RIGA}) · soglia testa {SOGLIA_TESTA:.0f} voti')

TR = os.environ.get('TRAKT_DIR', '/app/.cache/trakt/users')
files = sorted(glob.glob(TR + '/show-*.json'))
if not files:
    raise SystemExit('nessun file Trakt trovato: montare .cache/trakt/users')
np.random.default_rng(20261208).shuffle(files)

casi = []   # (righe_semi, plays_semi, oro, medium)
for f in files:
    u = os.path.basename(f)[len('show-'):-len('.json')]
    ch, righe, plays, eta = K.storia_trakt(u, ordine='cronologico')
    if len(righe) < int(P.BANCO_MIN_TITOLI):
        continue
    taglio = int(len(righe) * float(P.TAGLIO_TEMPORALE))
    if taglio < 2 or len(righe) - taglio < 2:
        continue
    for med in ('movie', 'series'):
        maschera = is_tv if med == 'series' else ~is_tv
        idx = np.flatnonzero(maschera[righe])
        if len(idx) < 4:
            continue
        locale = idx[:max(2, int(len(idx) * float(P.TAGLIO_TEMPORALE)))]
        if len(locale) < 2 or len(idx) - len(locale) < 2:
            continue
        casi.append((
            [int(righe[i]) for i in locale],
            [float(plays[i]) for i in locale],
            np.unique(np.array([int(righe[i]) for i in idx[len(locale):]], dtype=np.int64)),
            med,
        ))
    if len(casi) >= UTENTI * 2:
        break
print(f'casi (utente x medium): {len(casi)} in {time.time()-T0:.1f}s')

def semi_di(righe_semi, plays_semi):
    return [{'key': keys[r], 'plays': float(pl), 'tipo': 'watched'}
            for r, pl in zip(righe_semi, plays_semi)]

def misura(gamma, delta, saga, regista, profilo, gate, residui, nome):
    P.RARITA_GAMMA = gamma
    P.RARITA_QUALITA_DELTA = delta
    P.DIVERSITA_SAGA_MAX = saga
    P.DIVERSITA_REGISTRA_MAX = regista  # inesistente: non deve esistere
    P.DIVERSITA_REGISTA_MAX = regista
    P.PROFILO_PESO = profilo
    P.PROFILO_GATE = gate
    P.RESIDUI_MAX_RIGHE = 6 if residui else 0

    tot_oro = 0
    presi = 0
    posti_vuoti = 0
    testa_slot = 0
    slot_pieni = 0
    righe_servite = []
    copertura = []
    distinti = set()
    saga20 = []
    ore = {'movie': [0, 0], 'series': [0, 0]}
    t = time.time()
    for righe_semi, plays_semi, oro, med in casi:
        semi = semi_di(righe_semi, plays_semi)
        esclusi = [keys[r] for r in righe_semi]
        shelves = I.scaffali(eng, semi, n=RIGHE, medium=med, W_aff=W, cap=PER_RIGA,
                             esclusi=esclusi, cand_cap=PER_RIGA)
        righe_servite.append(len(shelves))
        copertura.append((len(set(righe_semi)) and None) or 0)
        serviti = []
        for sh in shelves:
            serviti.extend(int(row_of[k['key']]) for k in sh.titoli if k['key'] in row_of)
        serviti = serviti[:POSTI]
        posti_vuoti += POSTI - len(serviti)
        tot_oro += len(oro)
        presi += int(np.isin(oro, serviti).sum())
        ore[med][0] += int(np.isin(oro, serviti).sum())
        ore[med][1] += len(oro)
        if serviti:
            arr = np.array(serviti)
            slot_pieni += len(arr)
            testa_slot += int((VOT[arr] >= SOGLIA_TESTA).sum())
            distinti.update(arr.tolist())
            for sh in shelves:
                idx20 = [row_of[k['key']] for k in sh.titoli[:20] if k['key'] in row_of]
                if idx20 and COLL is not None:
                    cc = COLL[idx20].astype(int); cc = cc[cc > 0]
                    saga20.append(int(np.bincount(cc).max()) if len(cc) else 0)
    dt = time.time() - t
    print(f'%-24s rec %5.2f%% | testa %3.0f%% | righe %4.1f | posti pieni %4.0f | saghe20 p90 %2.0f max %2d '
          f'| diramazione film %5.2f%% serie %5.2f%% | %4.1fs'
          % (nome, 100 * presi / max(tot_oro, 1), 100 * testa_slot / max(slot_pieni, 1),
             np.mean(righe_servite), slot_pieni / max(len(casi), 1) ,
             np.percentile(saga20, 90) if saga20 else 0, max(saga20) if saga20 else 0,
             100 * ore['movie'][0] / max(ore['movie'][1], 1), 100 * ore['series'][0] / max(ore['series'][1], 1), dt),
          flush=True)
    return {'nome': nome, 'rec': 100 * presi / max(tot_oro, 1), 'testa': 100 * testa_slot / max(slot_pieni, 1),
            'righe': float(np.mean(righe_servite)), 'distinti': len(distinti)}

print('\n%-24s %-9s' % ('configurazione', '') + '  (rec = quota del futuro finita nei posti serviti)')
ris = []
ris.append(misura(0.0, 0.0, 0, 0, 0.0, 200, False, 'produzione (tutto spento)'))
ris.append(misura(0.75, 1.0, 1, 2, 0.0, 200, False, 'rarita+qualita+cap'))
ris.append(misura(0.75, 1.0, 1, 2, 0.0, 200, True, '+ residui'))
for profilo in (0.15, 0.30):
    for residui in (False, True):
        ris.append(misura(0.75, 1.0, 1, 2, profilo, 200, residui,
                          f'+ profilo {profilo:.2f}' + (' + residui' if residui else '')))
for gate in (100, 400):
    ris.append(misura(0.75, 1.0, 1, 2, 0.30, gate, True, f'+ profilo 0.30 gate {gate}'))
json.dump(ris, open('/out/banco_scaffali.json', 'w'), indent=1)
print(f'\ntotale {time.time()-T0:.0f}s')
