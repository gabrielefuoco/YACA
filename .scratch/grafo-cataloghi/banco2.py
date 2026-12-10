"""BANCO 2 — la camminata paga i popolari: quali leve la raddrizzano, e a che prezzo.

Aggiunge al banco base:
  · gamma di rarita' piu' alti (0.75, 1.0)
  · PAVIMENTO di qualita' (VAVE>=6.4, VOT>=150) come filtro candidati — quello che il motore V10
    aveva (PAVIMENTO_VAVE_MIN, PAVIMENTO_VOT_MIN) e che il percorso V46 servito NON applica
  · CAP ANTI-SAGA / ANTI-REGISTA sul top-20 (DIVERSITA_SAGA_MAX=1, DIVERSITA_REGISTA_MAX=2),
    greedily, dopo l'ordinamento
KPI nuovi: quota di "testa" (top 5% per voti) e di "coda" fra i 20 serviti = quanto e' popolare
cio' che l'utente vede davvero.
"""
import sys, glob, os, time
import numpy as np
sys.path.insert(0, 'services')
from graph import canon as K, camminata as cam, provenance as PV, parametri as P

UTENTI = int(os.environ.get('UTENTI', '100'))
NS = (20,)
Tr = PV.leggi('services/graph/data/v46-transizione/transizione-pota16.npz')[0].tocsr()
keys, row_of, N, is_tv = K.titoli()
meta = K.metadati()
VOT = np.asarray(meta['VOT'], float); VAVE = np.asarray(meta['VAVE'], float); NEP = np.asarray(meta['NEP'], float)
COLL = meta.get('COLL'); DIR = meta.get('DIR')
voti_cat = K.voti()
SI = K.auto_informazione(voti_cat)
fas = K.fasce(voti_cat)
PAV = (VAVE >= float(P.PAVIMENTO_VAVE_MIN)) & (VOT >= float(P.PAVIMENTO_VOT_MIN))
print(f'pavimento qualita (VAVE>={P.PAVIMENTO_VAVE_MIN}, VOT>={P.PAVIMENTO_VOT_MIN}): '
      f'{PAV.sum():,} candidati su {N:,} ({100*PAV.mean():.0f}%)')

files = sorted(glob.glob('.cache/trakt/users/show-*.json'))
np.random.default_rng(20261208).shuffle(files)
utenti = []
for f in files:
    u = os.path.basename(f)[len('show-'):-len('.json')]
    _, righe, plays, _ = K.storia_trakt(u, ordine='cronologico')
    if len(righe) < int(P.BANCO_MIN_TITOLI):
        continue
    utenti.append((u, righe, plays))
    if len(utenti) >= UTENTI:
        break
camm = []
for u, righe, plays in utenti:
    taglio = int(len(righe) * float(P.TAGLIO_TEMPORALE))
    if taglio < 1 or len(righe) - taglio < 5:
        continue
    seme, oro = righe[:taglio], righe[taglio:]
    r = cam.ppr(Tr, seme=seme, pesi=cam.pesi_semi(seme, plays[:taglio], NEP),
                alpha=float(P.ALPHA), iters=int(P.ITER), normalizza=True, tol=getattr(P, 'PPR_TOL', 1e-5))
    camm.append((righe, seme, np.unique(oro), r))
print(f'camminate: {len(camm)}')

def top20_con_cap(order, escludi_cap=True, n=20):
    """Prende i primi n rispettando al piu' 1 titolo per collection e 2 per regista."""
    visti_c = {}
    visti_d = {}
    out = []
    for idx in order:
        if len(out) >= n: break
        c = int(COLL[idx]) if COLL is not None else 0
        d = int(DIR[idx]) if DIR is not None else 0
        if escludi_cap:
            if c > 0:
                if visti_c.get(c, 0) >= int(P.DIVERSITA_SAGA_MAX): continue
            if d > 0:
                if visti_d.get(d, 0) >= int(P.DIVERSITA_REGISTA_MAX): continue
        out.append(idx)
        if c > 0: visti_c[c] = visti_c.get(c, 0) + 1
        if d > 0: visti_d[d] = visti_d.get(d, 0) + 1
    return np.array(out)

def accumula(store, nome, score, seme, oro, usa_pavimento=False, cap=False):
    s = score.copy()
    visti = np.zeros(N, bool); visti[seme] = True
    s[visti] = -np.inf
    if usa_pavimento: s[~PAV] = -np.inf
    d = store.setdefault(nome, {'rk': [], 'fb': [], 'si': [], 'top': []})
    if cap:
        cand = np.flatnonzero(np.isfinite(s))
        pre = cand[np.argsort(-s[cand], kind='stable')[:400]]   # i 400 migliori, poi cap
        top = top20_con_cap(pre)
        d['rk'].append(np.full(len(oro), 10**6)); d['fb'].append(fas[oro]); d['si'].append(SI[oro])
        d['top'].append(set(top.tolist()))
    else:
        order = np.argsort(-s, kind='stable')
        rank = np.empty(N, np.int32); rank[order] = np.arange(N, dtype=np.int32)
        d['rk'].append(rank[oro]); d['fb'].append(fas[oro]); d['si'].append(SI[oro])
        d['top'].append(set(order[:20].tolist()))

store = {}
for righe, seme, oro, r in camm:
    accumula(store, 'base', r, seme, oro)
    accumula(store, 'SI 0.50', r * SI**0.50, seme, oro)
    accumula(store, 'SI 0.75', r * SI**0.75, seme, oro)
    accumula(store, 'SI 1.00', r * SI**1.00, seme, oro)
    accumula(store, 'base + pavimento', r, seme, oro, usa_pavimento=True)
    accumula(store, 'SI0.50 + pavimento', r * SI**0.50, seme, oro, usa_pavimento=True)
    accumula(store, 'SI0.50 + cap saga', r * SI**0.50, seme, oro, cap=True)

print('\n%-20s %7s | %6s %6s %6s | %6s | %6s %6s | %8s %8s' %
      ('variante', 'rec@20', 'testa', 'mezzo', 'coda', 'SI-rec', 'slot-t', 'slot-c', 'voti-med', 'saghe-max'))
print('-' * 104)
base = store['base']['top']
for nome, d in store.items():
    rk = np.concatenate(d['rk']); fb = np.concatenate(d['fb']); si = np.concatenate(d['si'])
    per = K.per_fascia(rk, fb, NS); si_rec = K.recall_si(rk, si, gamma=1.0, NS=NS)
    topsi = np.concatenate([np.array(list(t)) for t in d['top']])
    q_t = 100 * (fas[topsi] == 0).mean(); q_c = 100 * (fas[topsi] == 2).mean()
    # saga massima per riga
    saghe = []
    for t in d['top']:
        arr = np.array(list(t))
        if COLL is None: saghe.append(0); continue
        cc = COLL[arr].astype(int); cc = cc[cc > 0]
        saghe.append(int(np.bincount(cc).max()) if len(cc) else 0)
    jac = np.mean([len(a & b) / max(len(a | b), 1) for a, b in zip(d['top'], base)])
    print('%-20s %6.2f%% | %5.2f%% %5.2f%% %5.2f%% | %5.2f%% | %5.0f%% %5.0f%% | %8.0f %9.0f  J %.2f'
          % (nome, per['tutto'][20], per['testa'][20], per['mezzo'][20], per['coda'][20],
             si_rec[20], q_t, q_c, np.median(VOT[topsi]), np.median(saghe), jac))
print()
print('slot-t / slot-c = % dei 20 posti serviti occupati da titoli della testa (top 5% voti) / della coda')
print('lift per fascia (recall@20 diviso il caso uniforme 20/76.497 = 0.026%):')
for nome in ('base', 'SI 0.50', 'SI 1.00'):
    rk = np.concatenate(store[nome]['rk']); fb = np.concatenate(store[nome]['fb'])
    per = K.per_fascia(rk, fb, NS); u = 100 * 20 / N
    print('   %-10s testa %4.0fx   mezzo %4.0fx   coda %4.0fx' %
          (nome, per['testa'][20] / u, per['mezzo'][20] / u, per['coda'][20] / u))
