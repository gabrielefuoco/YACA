import sys, numpy as np
sys.path.insert(0, 'services')
from graph import provenance as PV, camminata as cam, canon as K

Tr = PV.leggi('services/graph/data/v46-transizione/transizione-pota16.npz')[0].tocsr()
W  = PV.leggi('services/graph/data/v46-vicini100/vicini-top100.npz')[0].tocsr()
keys, row_of, N, is_tv = K.titoli()
meta = K.metadati()
VOT=np.asarray(meta['VOT'],float); VAVE=np.asarray(meta['VAVE'],float); ANNO=np.asarray(meta['ANNO'],float); TIT=meta['TIT']
print('N canone', N, 'Tr nnz', Tr.nnz, 'W nnz', W.nnz)

indeg = np.asarray((W>0).sum(0)).ravel().astype(float)
print('indeg: median %.0f p90 %.0f p99 %.0f max %.0f' % (np.median(indeg), np.percentile(indeg,90), np.percentile(indeg,99), indeg.max()))
sortv = np.sort(VOT[VOT>0]); sorti=np.sort(indeg)
def pct(a,v): return 100.0*np.searchsorted(a,v)/len(a)

def walk(seedkeys, cap=20, medium=None):
    righe=[row_of[k] for k in seedkeys if k in row_of]
    if not righe: return []
    r = cam.ppr(Tr, seme=righe, pesi=np.ones(len(righe)), alpha=0.60, iters=20, normalizza=True, tol=1e-5)
    cand=r.copy()
    if medium=='series': cand[~is_tv]=-np.inf
    if medium=='movie': cand[is_tv]=-np.inf
    cand[righe]=-np.inf
    idx=np.argsort(-cand)[:cap]
    return [(keys[i], float(cand[i])) for i in idx if np.isfinite(cand[i])]

serie=['tv:272418','tv:246','tv:213306','tv:31724','tv:158373','tv:94997','tv:295778','tv:94664','tv:60846','tv:280049','tv:196950','tv:42671']
film=['movie:872585','movie:1266798','movie:12477']
print('\n--- semi serie nel canone: %d/%d ; film: %d/%d' % (sum(k in row_of for k in serie),len(serie),sum(k in row_of for k in film),len(film)))
for k in serie+film:
    if k in row_of:
        i=row_of[k]; print(f'   {k:16s} {TIT[i][:38]:40s} voti={VOT[i]:8.0f} vave={VAVE[i]:.1f} indeg={indeg[i]:.0f}')
    else: print(f'   {k:16s} FUORI CANONE')

for tag,semi,med in (('SERIE (12 semi)',serie,'series'),('FILM (3 semi)',film,'movie')):
    res=walk(semi,20,med)
    if not res: continue
    rows=[row_of[k] for k,_ in res]
    print(f'\n=== PPR {tag} -> top20')
    for k,p in res:
        i=row_of[k]
        print(f'   {TIT[i][:40]:42s} {int(ANNO[i]) if ANNO[i] else 0}  voti={VOT[i]:7.0f} (p{pct(sortv,VOT[i]):3.0f}) indeg={indeg[i]:5.0f} (p{pct(sorti,indeg[i]):3.0f}) ppr={p:.2e}')
    print(f'   >> media voti top20={VOT[rows].mean():.0f} (mediana canone {np.median(VOT[VOT>0]):.0f}) ; indeg media={indeg[rows].mean():.0f} (mediana {np.median(indeg):.0f})')
