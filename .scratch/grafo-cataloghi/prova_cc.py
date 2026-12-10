"""Prova del Correlation Clustering del senior sui SEMI VERI del profilo (artefatti di produzione)."""
import json, os, sys
import numpy as np
from scipy.optimize import LinearConstraint, Bounds, milp
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
sys.path.insert(0, '/app/services')
from graph import canon as K
import graph.interessi as I
from graph.runtime.engine import Engine

def coesione(S, m):
    if len(m) < 2: return 1.0, 1.0
    sub = S[np.ix_(m, m)]; iu = np.triu_indices(len(m), k=1)
    return float(sub[iu].mean()), float(sub[iu].min())

def _milp(sub, th):
    m = sub.shape[0]
    if m == 1: return [[0]]
    if m == 2: return [[0,1]] if sub[0,1] >= th else [[0],[1]]
    pairs = [(i,j) for i in range(m) for j in range(i+1,m)]
    pix = {p:k for k,p in enumerate(pairs)}
    c = np.array([-(float(sub[i,j]) - th) for i,j in pairs])
    rows, cols, data, rid = [], [], [], 0
    for i in range(m):
        for j in range(i+1,m):
            ij = pix[(i,j)]
            for k in range(j+1,m):
                ik, jk = pix[(i,k)], pix[(j,k)]
                for a,b,d in ((ij,jk,ik),(ij,ik,jk),(ik,jk,ij)):
                    rows += [rid,rid,rid]; cols += [a,b,d]; data += [1.0,1.0,-1.0]; rid += 1
    A = csr_matrix((data,(rows,cols)), shape=(rid,len(pairs)))
    r = milp(c=c, integrality=np.ones(len(pairs),dtype=np.int8),
             bounds=Bounds(np.zeros(len(pairs)), np.ones(len(pairs))),
             constraints=LinearConstraint(A, -np.inf, np.ones(rid)))
    if not r.success or r.x is None: return _greedy(sub, th)
    adj = np.zeros((m,m), np.int8)
    for (i,j),v in zip(pairs, r.x):
        if v > 0.5: adj[i,j] = adj[j,i] = 1
    nc, lab = connected_components(csr_matrix(adj), directed=False)
    g = [[] for _ in range(nc)]
    for n_,l in enumerate(lab): g[int(l)].append(n_)
    return g

def _greedy(sub, th):
    m = sub.shape[0]; W = sub - th; np.fill_diagonal(W, 0.0)
    cl = [[i] for i in range(m)]
    while len(cl) > 1:
        best, bp = 0.0, None
        for a in range(len(cl)):
            for b in range(a+1, len(cl)):
                g = float(W[np.ix_(cl[a], cl[b])].sum())
                if g > best + 1e-12: best, bp = g, (a,b)
        if bp is None: break
        a,b = bp; cl[a] = sorted(cl[a]+cl[b]); cl.pop(b)
    return [c for c in cl if c]

def min_pair(S, mem, thr):
    if len(mem) <= 2 or thr <= 0: return [mem]
    _, w = coesione(S, mem)
    if w >= thr: return [mem]
    sub = S[np.ix_(mem, mem)]; m = len(mem); iu = np.triu_indices(m, k=1)
    k = int(np.argmin(sub[iu])); p1, p2 = int(iu[0][k]), int(iu[1][k])
    g1, g2 = [mem[p1]], [mem[p2]]
    for i in range(m):
        if i in (p1,p2): continue
        (g1 if sub[i,p1] >= sub[i,p2] else g2).append(mem[i])
    return min_pair(S, sorted(g1), thr) + min_pair(S, sorted(g2), thr)

def cluster_correlation(S, th=0.14, maxc=16, guard=0.02):
    n = S.shape[0]
    if n < 2: return [], list(range(n))
    pos = (S >= th).astype(np.int8); np.fill_diagonal(pos, 0)
    nc, lab = connected_components(csr_matrix(pos), directed=False)
    valid, iso = [], []
    for cid in range(nc):
        nodes = np.where(lab == cid)[0].tolist()
        if len(nodes) == 1: iso.append(nodes[0]); continue
        sub = S[np.ix_(nodes, nodes)]
        groups = _milp(sub, th) if len(nodes) <= maxc else _greedy(sub, th)
        for g in groups:
            gg = sorted(nodes[i] for i in g)
            if len(gg) < 2: iso.extend(gg); continue
            for p in min_pair(S, gg, guard):
                (valid if len(p) >= 2 else iso).append(p) if len(p) >= 2 else iso.extend(p)
    valid.sort(key=lambda c: (-len(c), -coesione(S, c)[0], c[0]))
    return valid, sorted(iso)

payloads = json.load(open('/tmp/payloads.json', encoding='utf-8'))
for pl in payloads.values():
    for s in pl['semi']:
        s.setdefault('key', f"{'tv' if s.get('medium')=='series' else 'movie'}:{s['tmdbId']}")
eng = Engine.carica_transizione(os.environ['YACA_TRANSIZIONE_PATH'])
W = I.carica_matrice_affinita(os.environ['YACA_VICINI_PATH'])
keys, row_of, N, is_tv = K.titoli(); TIT = K.metadati()['TIT']

for modo in ('film', 'serie'):
    semi = payloads[modo]['semi']
    semi = [s for s in semi if payloads[modo]['medium'] != 'series' or True]
    idx = [row_of[s['key']] for s in semi]
    S = I.calcola_sim_affinity(np.array(idx), W)
    print('\n' + '=' * 100)
    print(f"{modo.upper()} · {len(semi)} semi · vecchio clustering: 2-4 righe con coesione 0,12-0,60")
    print('=' * 100)
    for th in (0.10, 0.14, 0.18):
        valid, iso = cluster_correlation(S.copy(), th)
        coh = [coesione(S, c)[0] for c in valid]
        print(f"\n  theta={th}: {len(valid)} cluster · coesione media {np.mean(coh) if coh else 0:.3f} "
              f"· min {np.min(coh) if coh else 0:.3f} · isolati {len(iso)}")
        for c, h in sorted(zip(valid, coh), key=lambda z: -z[1]):
            tipi = ','.join(sorted({semi[i].get('tipo','?')[:4] for i in c}))
            print(f"     coh={h:.3f} [{tipi:22s}] " + ' · '.join(TIT[idx[i]][:26] for i in c))
        if iso:
            print('     isolati: ' + ' · '.join(f"{TIT[idx[i]][:22]}({semi[i].get('tipo','?')[:4]})" for i in iso))
