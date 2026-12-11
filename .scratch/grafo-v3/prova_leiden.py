import sys, json, re
sys.path.insert(0, '/app/services')
import numpy as np, scipy.sparse as sp
from graph import canon as K
import graph.interessi as I
W = I.carica_matrice_affinita('/app/services/graph/data/v46-vicini100/vicini-top100.npz').tocsr()
keys, row_of, N, is_tv = K.titoli(); TIT = K.metadati().get('TIT'); ANNO = np.asarray(K.metadati()['ANNO'])
d = json.load(open('/tmp/seeds_reoz.json'))
def num(v):
    m = re.search(r'(\d+)$', str(v) or ''); return int(m.group(1)) if m else None
semi, visti = [], set()
for h in d['hist']:
    t = num(h['tmdbId'])
    if not t: continue
    k = f"{'movie' if h['type']=='movie' else 'tv'}:{t}"
    if k in visti: continue
    visti.add(k); semi.append((k, 'watched'))
for it in d['items']:
    if it['removed'] or not str(it['id']).startswith(('tt', 'tmdb:')): continue
    t = num(it['id'])
    if not t: continue
    k = f"{'tv' if it['type'] in ('series','tv','anime') else 'movie'}:{t}"
    if k in visti: continue
    visti.add(k); semi.append((k, 'library'))
print(f'semi: {len(semi)}')

import igraph as ig, leidenalg
for med in ('movie', 'tv'):
    sub = [(k, t) for k, t in semi if k.startswith(med + ':') and k in row_of]
    righe = np.array([row_of[k] for k, _ in sub], dtype=np.int64)
    n = len(righe)
    Wsym = W.maximum(W.T).tocsr()
    S1 = Wsym[righe][:, righe].toarray()
    S2 = (Wsym[righe] @ Wsym[:, righe]).toarray()
    for alpha in (0.0, 0.3, 0.5):
        S = S1 + alpha * S2
        np.fill_diagonal(S, 0.0)
        mx = S.max() or 1.0
        Sn = S / mx
        g = ig.Graph.Weighted_Adjacency((Sn > 1e-4).astype(float).tolist(), mode='undirected', attr='weight', loops=False)
        for e in g.es: e['weight'] = float(Sn[e.source, e.target])
        target = max(3, round(n / 6))
        best, bestd = None, 10**9
        for gamma in (0.2, 0.35, 0.5, 0.7, 1.0, 1.5, 2.0, 3.0):
            part = leidenalg.find_partition(g, leidenalg.RBConfigurationVertexPartition, resolution_parameter=gamma, seed=42, weights='weight')
            nc = len([c for c in part if len(c) > 0])
            if abs(nc - target) < bestd: best, bestd, bestg = part, abs(nc - target), gamma
        comm = [sorted(c) for c in best if len(c) > 0]
        soli = sum(1 for c in comm if len(c) == 1)
        print(f'\n== {med}: {n} semi, alpha={alpha}, gamma={bestg} -> {len(comm)} comunita, {soli} da solo')
        for c in sorted(comm, key=lambda x: -len(x))[:8]:
            nomi = ', '.join(str(TIT[righe[i]])[:24] for i in c[:5])
            print(f'   [{len(c):2d}] {nomi}')
