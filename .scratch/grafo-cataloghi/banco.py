"""BANCO: la camminata paga i popolari? e cosa cambia normalizzando?

Protocollo dichiarato in parametri.py (non inventato):
  · utenti Trakt in .cache/trakt/users/ (4.452 file locali)
  · split TEMPORALE 70/30 (TAGLIO_TEMPORALE): il passato semina, il futuro e' l'oro
  · semi pesati con camminata.pesi_semi; PPR alpha=0.60, 20 iterazioni
  · esclusi = SOLO i semi (l'oro deve restare candidato)
  · metriche per fascia (canon.fasce): testa = top 5% per voti, mezzo, coda
    · recall@20 e recall STRATIFICATO, + recall pesato per auto-informazione (recall_si)
    · controllo del banale: ranghi_popolare
Varianti: r, r/prior^b, r*SI^g, r/prior^b*SI^g, con prior = stazionaria e = media del banco.
"""
import sys, glob, os, time
import numpy as np
sys.path.insert(0, 'services')
from graph import canon as K, camminata as cam, provenance as PV, parametri as P

UTENTI = int(os.environ.get('UTENTI', '100'))
NS = (20,)
T0 = time.time()
Tr = PV.leggi('services/graph/data/v46-transizione/transizione-pota16.npz')[0].tocsr()
keys, row_of, N, is_tv = K.titoli()
meta = K.metadati(); VOT = np.asarray(meta['VOT'], float); NEP = np.asarray(meta['NEP'], float)
voti_cat = K.voti()
SI = K.auto_informazione(voti_cat)
fas = K.fasce(voti_cat)
deg = np.asarray((Tr > 0).sum(0)).ravel().astype(float)
attivi = np.flatnonzero(deg > 0)
prior_deg = cam.ppr(Tr, seme=attivi, pesi=np.ones(len(attivi)), alpha=float(P.ALPHA),
                    iters=40, normalizza=True, tol=1e-9)
prior_deg /= prior_deg.sum()
print(f'canone {N} · archi {Tr.nnz:,} · fasce testa/mezzo/coda = {(fas==0).sum():,}/{(fas==1).sum():,}/{(fas==2).sum():,}')
print(f'prior_deg pronta in {time.time()-T0:.1f}s · corr(log prior, log voti) = %.3f'
      % np.corrcoef(np.log1p(prior_deg[attivi]), np.log1p(VOT[attivi]))[0, 1])

files = sorted(glob.glob('.cache/trakt/users/show-*.json'))
np.random.default_rng(20261208).shuffle(files)
utenti = []
for f in files:
    u = os.path.basename(f)[len('show-'):-len('.json')]
    chiavi, righe, plays, eta = K.storia_trakt(u, ordine='cronologico')
    if len(righe) < int(P.BANCO_MIN_TITOLI):
        continue
    utenti.append((u, righe, plays))
    if len(utenti) >= UTENTI:
        break
print(f'utenti nel banco: {len(utenti)}')

# --- passata 1: le camminate (una per utente) e la media del banco
camm = []
r_avg_acc = np.zeros(N)
for u, righe, plays in utenti:
    taglio = int(len(righe) * float(P.TAGLIO_TEMPORALE))
    if taglio < 1 or len(righe) - taglio < 5:
        continue
    seme, oro = righe[:taglio], righe[taglio:]
    r = cam.ppr(Tr, seme=seme, pesi=cam.pesi_semi(seme, plays[:taglio], NEP),
                alpha=float(P.ALPHA), iters=int(P.ITER), normalizza=True,
                tol=getattr(P, 'PPR_TOL', 1e-5))
    r_avg_acc += r
    camm.append((u, righe, seme, np.unique(oro), r))
prior_avg = r_avg_acc / len(camm); prior_avg /= prior_avg.sum()
print(f'camminate: {len(camm)} in {time.time()-T0:.1f}s · corr(log prior_avg, log voti) = %.3f'
      % np.corrcoef(np.log1p(prior_avg[attivi]), np.log1p(VOT[attivi]))[0, 1])

def accumula(store, nome, r, seme, oro, visti_mask):
    s = np.where(~visti_mask, r, -np.inf)
    order = np.argsort(-s, kind='stable')          # rango pieno, non solo top-20
    rank = np.empty(N, np.int32); rank[order] = np.arange(N, dtype=np.int32)
    d = store.setdefault(nome, {'rk': [], 'fb': [], 'si': [], 'vot': [], 'top': []})
    d['rk'].append(rank[oro]); d['fb'].append(fas[oro]); d['si'].append(SI[oro])
    d['vot'].append(np.median(VOT[order[:20]])); d['top'].append(order[:20])

store = {}
for u, righe, seme, oro, r in camm:
    visti = np.zeros(N, bool); visti[seme] = True
    for b in (0.0, 0.25, 0.50, 0.75, 1.00):
        accumula(store, f'deg {b:.2f}', r / prior_deg**b if b else r, seme, oro, visti)
    for g in (0.25, 0.50):
        accumula(store, f'SI  {g:.2f}', r * SI**g, seme, oro, visti)
    for b in (0.25, 0.50, 0.75, 1.00):
        accumula(store, f'avg {b:.2f}', r / prior_avg**b, seme, oro, visti)
    accumula(store, 'deg.50+SI.25', (r / prior_deg**0.5) * SI**0.25, seme, oro, visti)
    accumula(store, 'avg.50+SI.25', (r / prior_avg**0.5) * SI**0.25, seme, oro, visti)
    accumula(store, 'BANALE popolarita', VOT.astype(float), seme, oro, visti)

print('\n%-17s %7s | %7s %7s %7s %9s | %8s %10s' %
      ('variante', 'rec@20', 'testa', 'mezzo', 'coda', 'mezzo+coda', 'SI-rec', 'voti top20'))
print('-' * 92)
base = store['deg 0.00']['top']
for nome, d in store.items():
    rk = np.concatenate(d['rk']); fb = np.concatenate(d['fb']); si = np.concatenate(d['si'])
    per = K.per_fascia(rk, fb, NS)
    si_rec = K.recall_si(rk, si, gamma=1.0, NS=NS)
    jac = np.mean([len(set(a) & set(b)) / max(len(set(a) | set(b)), 1) for a, b in zip(d['top'], base)])
    print('%-17s %6.2f%% | %6.2f%% %6.2f%% %6.2f%% %8.2f%% | %7.2f%% %10.0f   J_base %.2f'
          % (nome, per['tutto'][20], per['testa'][20], per['mezzo'][20], per['coda'][20],
             per['mezzo+coda'][20], si_rec[20], np.median(d['vot']), jac))
print('\n(testo: recall@20 = quota dell\'oro futuro che finisce nei 20 serviti)')
