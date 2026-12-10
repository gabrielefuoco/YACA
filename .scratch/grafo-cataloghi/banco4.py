"""BANCO 4 — rarita' x QUALITA': la griglia (gamma, delta) e il prezzo in qualita' del servito.

Il difetto osservato sul profilo reale: SI penalizza il vote_count, che per un titolo 2026 e' basso PER
COSTRUZIONE, e per un B-movie del 1987 e' basso perche' nessuno l'ha visto. Due cose diverse. Il termine
di qualita' e' la formula bayesiana gia' dichiarata in parametri.py (BAYESIAN_M=300, C=6.5) modulata da
RANKING_BAYES_BASE=7.0 ed RANKING_BAYES_EXP=1.5: Q = (bayes/7.0)**1.5.

Metriche di qualita': mediana di VAVE e quota di titoli con VAVE < 6.0 fra i 20 serviti.
"""
import sys, glob, os
import numpy as np
sys.path.insert(0, 'services')
from graph import canon as K, camminata as cam, provenance as PV, parametri as P

UTENTI = int(os.environ.get('UTENTI', '100'))
Tr = PV.leggi('services/graph/data/v46-transizione/transizione-pota16.npz')[0].tocsr()
keys, row_of, N, is_tv = K.titoli(); m = K.metadati()
VOT = np.asarray(m['VOT'], float); VAVE = np.asarray(m['VAVE'], float); NEP = np.asarray(m['NEP'], float)
SI = K.auto_informazione(K.voti())
sv = np.sort(VOT[VOT > 0]); t1 = np.quantile(VOT[VOT > 0], 0.95)
fas = K.fasce(K.voti())
M, C = float(P.BAYESIAN_M), float(P.BAYESIAN_C)
BAYES = (M * C + VOT * VAVE) / (M + VOT)
Q = (BAYES / float(P.RANKING_BAYES_BASE)) ** float(P.RANKING_BAYES_EXP)

files = sorted(glob.glob('.cache/trakt/users/show-*.json'))
np.random.default_rng(20261208).shuffle(files)
utenti = []
for f in files:
    u = os.path.basename(f)[len('show-'):-len('.json')]
    _, righe, plays, _ = K.storia_trakt(u, ordine='cronologico')
    if len(righe) < int(P.BANCO_MIN_TITOLI): continue
    utenti.append((u, righe, plays))
    if len(utenti) >= UTENTI: break
camm = []
for u, righe, plays in utenti:
    t = int(len(righe) * float(P.TAGLIO_TEMPORALE))
    if t < 1 or len(righe) - t < 5: continue
    seme, oro = righe[:t], righe[t:]
    r = cam.ppr(Tr, seme=seme, pesi=cam.pesi_semi(seme, plays[:t], NEP),
                alpha=float(P.ALPHA), iters=int(P.ITER), normalizza=True, tol=getattr(P, 'PPR_TOL', 1e-5))
    camm.append((righe, seme, np.unique(oro), r))

GAMMAS = (0.0, 0.5, 0.75, 1.0)
DELTAS = (0.0, 0.5, 1.0)
print('%-6s %-6s %7s | %6s %6s %6s | %6s | %5s %5s | %8s %7s %7s' %
      ('gamma', 'delta', 'rec@20', 'testa', 'mezzo', 'coda', 'SI-rec', 'sl-t', 'sl-c', 'voti', 'vave', 'vave<6'))
for g in GAMMAS:
    for d in DELTAS:
        rk, fb, si, tops = [], [], [], []
        for righe, seme, oro, r in camm:
            s = r * (SI ** g) * (Q ** d)
            block = np.zeros(N, bool); block[seme] = True
            s[block] = -np.inf
            order = np.argsort(-s, kind='stable')
            rank = np.empty(N, np.int32); rank[order] = np.arange(N, dtype=np.int32)
            rk.append(rank[oro]); fb.append(fas[oro]); si.append(SI[oro]); tops.append(order[:20])
        rk = np.concatenate(rk); fb = np.concatenate(fb); si = np.concatenate(si)
        topsi = np.concatenate(tops)
        per = K.per_fascia(rk, fb, (20,)); sirec = K.recall_si(rk, si, 1.0, (20,))
        print('%-6.2f %-6.2f %6.2f%% | %5.2f%% %5.2f%% %5.2f%% | %5.2f%% | %4.0f%% %4.0f%% | %8.0f %7.2f %6.0f%%'
              % (g, d, per['tutto'][20], per['testa'][20], per['mezzo'][20], per['coda'][20], sirec[20],
                 100*(fas[topsi] == 0).mean(), 100*(fas[topsi] == 2).mean(),
                 np.median(VOT[topsi]), np.median(VAVE[topsi]), 100*(VAVE[topsi] < 6.0).mean()))
