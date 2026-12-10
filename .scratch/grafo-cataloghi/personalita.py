"""La camminata e' PERSONALE? Due utenti diversi ricevono le stesse 20 cose?

Metriche:
  · Jaccard medio fra i top-20 di coppie di utenti diversi (base / SI / popolarita')
  · titoli distinti serviti a 100 utenti su 2.000 posti
  · Jaccard fra i top-20 dello STESSO utente con due sottoinsiemi di semi diversi (stabilita')
"""
import sys, glob, os, itertools
import numpy as np
sys.path.insert(0, 'services')
from graph import canon as K, camminata as cam, provenance as PV, parametri as P

UTENTI = int(os.environ.get('UTENTI', '100'))
Tr = PV.leggi('services/graph/data/v46-transizione/transizione-pota16.npz')[0].tocsr()
keys, row_of, N, is_tv = K.titoli(); m = K.metadati()
VOT = np.asarray(m['VOT'], float); NEP = np.asarray(m['NEP'], float)
SI = K.auto_informazione(K.voti())
files = sorted(glob.glob('.cache/trakt/users/show-*.json'))
np.random.default_rng(20261208).shuffle(files)
utenti = []
for f in files:
    u = os.path.basename(f)[len('show-'):-len('.json')]
    _, righe, plays, _ = K.storia_trakt(u, ordine='cronologico')
    if len(righe) < int(P.BANCO_MIN_TITOLI): continue
    utenti.append((u, righe, plays))
    if len(utenti) >= UTENTI: break

def tops(fn, medium='movie', cap=None):
    out = []
    for u, righe, plays in utenti:
        t = int(len(righe) * float(P.TAGLIO_TEMPORALE))
        if t < 1 or len(righe) - t < 5: continue
        seme = righe[:t]
        r = cam.ppr(Tr, seme=seme, pesi=cam.pesi_semi(seme, plays[:t], NEP),
                    alpha=float(P.ALPHA), iters=int(P.ITER), normalizza=True, tol=getattr(P, 'PPR_TOL', 1e-5))
        s = fn(r).copy()
        block = np.zeros(N, bool); block[seme] = True
        if medium == 'movie': block |= is_tv
        s[block] = -np.inf
        cand = np.flatnonzero(np.isfinite(s))
        order = cand[np.argsort(-s[cand], kind='stable')]
        out.append(set(order[:20].tolist()))
    return out

def jac_medio(T, campione=400):
    rng = np.random.default_rng(7)
    coppie = [tuple(rng.choice(len(T), 2, replace=False)) for _ in range(campione)]
    v = [len(T[a] & T[b]) / max(len(T[a] | T[b]), 1) for a, b in coppie]
    return float(np.mean(v))

print('%-18s %10s %12s %14s %12s' % ('variante', 'Jaccard', 'distinti', 'riempimento', 'voti med'))
for nome, fn in (('base (massa)', lambda r: r),
                 ('SI 0.25', lambda r: r * SI**0.25),
                 ('SI 0.50', lambda r: r * SI**0.50),
                 ('SI 0.75', lambda r: r * SI**0.75),
                 ('POPOLARITA (banale)', lambda r: VOT.astype(float))):
    T = tops(fn)
    u = set().union(*T)
    voti = np.median([np.median(VOT[list(t)]) for t in T])
    print('%-18s %9.2f %11d %13.1f%% %11.0f'
          % (nome, jac_medio(T), len(u), 100*len(u)/sum(len(t) for t in T), voti))
