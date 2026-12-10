"""BANCO 3 — chiusura: cap anti-saga (misurato bene), scomposizione per medium, p90 saghe."""
import sys, glob, os
import numpy as np
sys.path.insert(0, 'services')
from graph import canon as K, camminata as cam, provenance as PV, parametri as P

UTENTI = int(os.environ.get('UTENTI', '100'))
Tr = PV.leggi('services/graph/data/v46-transizione/transizione-pota16.npz')[0].tocsr()
keys, row_of, N, is_tv = K.titoli()
meta = K.metadati()
VOT = np.asarray(meta['VOT'], float); VAVE = np.asarray(meta['VAVE'], float); NEP = np.asarray(meta['NEP'], float)
COLL = meta.get('COLL'); DIR = meta.get('DIR')
voti_cat = K.voti(); SI = K.auto_informazione(voti_cat); fas = K.fasce(voti_cat)

files = sorted(glob.glob('.cache/trakt/users/show-*.json'))
np.random.default_rng(20261208).shuffle(files)
utenti = []
for f in files:
    u = os.path.basename(f)[len('show-'):-len('.json')]
    _, righe, plays, _ = K.storia_trakt(u, ordine='cronologico')
    if len(righe) < int(P.BANCO_MIN_TITOLI):
        continue
    utenti.append((u, righe, plays))
    if len(utenti) >= UTENTI: break

def cap_top(order, n=20):
    vc, vd, out = {}, {}, []
    for idx in order:
        if len(out) >= n: break
        c = int(COLL[idx]) if COLL is not None else 0
        d = int(DIR[idx]) if DIR is not None else 0
        if c > 0 and vc.get(c, 0) >= int(P.DIVERSITA_SAGA_MAX): continue
        if d > 0 and vd.get(d, 0) >= int(P.DIVERSITA_REGISTA_MAX): continue
        out.append(idx)
        if c > 0: vc[c] = vc.get(c, 0) + 1
        if d > 0: vd[d] = vd.get(d, 0) + 1
    return out

def corsa(nome, fn, cap=False, medium=None):
    rk, fb, si, tops = [], [], [], []
    for u, righe, plays in utenti:
        taglio = int(len(righe) * float(P.TAGLIO_TEMPORALE))
        if taglio < 1 or len(righe) - taglio < 5: continue
        seme, oro = righe[:taglio], righe[taglio:]
        r = cam.ppr(Tr, seme=seme, pesi=cam.pesi_semi(seme, plays[:taglio], NEP),
                    alpha=float(P.ALPHA), iters=int(P.ITER), normalizza=True, tol=getattr(P, 'PPR_TOL', 1e-5))
        s = fn(r).copy()
        blocker = np.zeros(N, bool); blocker[seme] = True
        if medium == 'movie': blocker |= is_tv
        elif medium == 'series': blocker |= ~is_tv
        s[blocker] = -np.inf
        cand = np.flatnonzero(np.isfinite(s))
        order = cand[np.argsort(-s[cand], kind='stable')]
        top = cap_top(order) if cap else order[:20]
        topset = set(np.array(top).tolist())
        g = oro if medium is None else oro[(~is_tv[oro]) if medium == 'movie' else is_tv[oro]]
        if len(g) == 0: continue
        pos = {int(x): i for i, x in enumerate(top)}
        rk.append(np.array([pos.get(int(x), 10**6) for x in g]))
        fb.append(fas[g]); si.append(SI[g]); tops.append(np.array(top))
    rk = np.concatenate(rk); fb = np.concatenate(fb); si = np.concatenate(si)
    topsi = np.concatenate(tops)
    per = K.per_fascia(rk, fb, (20,)); sirec = K.recall_si(rk, si, 1.0, (20,))
    sag = []
    for t in tops:
        cc = COLL[t].astype(int) if COLL is not None else np.array([])
        cc = cc[cc > 0]
        sag.append(int(np.bincount(cc).max()) if len(cc) else 0)
    return dict(nome=nome, rec=per['tutto'][20], t=per['testa'][20], m=per['mezzo'][20],
                c=per['coda'][20], si=sirec[20], qt=100*(fas[topsi]==0).mean(),
                qc=100*(fas[topsi]==2).mean(), vot=np.median(VOT[topsi]),
                saga_p90=np.percentile(sag, 90), saga_max=max(sag))

v = lambda r: r
s5 = lambda r: r * SI**0.50
s7 = lambda r: r * SI**0.75
print('%-26s %7s | %6s %6s %6s | %6s | %5s %5s | %7s %6s %5s' %
      ('variante', 'rec@20', 'testa', 'mezzo', 'coda', 'SI-rec', 'sl-t', 'sl-c', 'voti', 'sg90', 'sgMx'))
for medium in (None, 'movie', 'series'):
    print('\n--- %s ---' % ('tutto il canone' if medium is None else medium))
    for nome, fn, cap in (('base', v, False), ('SI 0.50', s5, False), ('SI 0.75', s7, False),
                          ('SI 0.50 + cap saga', s5, True), ('base + cap saga', v, True)):
        d = corsa(nome, fn, cap=cap, medium=medium)
        print('%-26s %6.2f%% | %5.2f%% %5.2f%% %5.2f%% | %5.2f%% | %4.0f%% %4.0f%% | %7.0f %6.0f %5d'
              % (d['nome'], 100*d['rec'], 100*d['t'], 100*d['m'], 100*d['c'], 100*d['si'],
                  d['qt'], d['qc'], d['vot'], d['saga_p90'], d['saga_max']))
