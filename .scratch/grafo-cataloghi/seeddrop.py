import sys, numpy as np, scipy.sparse as sp
sys.path.insert(0,'services')
from graph import canon as K, camminata as cam
from graph.runtime.engine import Engine
import graph.interessi as I

eng = Engine.carica_transizione('services/graph/data/v46-transizione/transizione-pota16.npz')
W = I.carica_matrice_affinita('services/graph/data/v46-vicini100/vicini-top100.npz')
keys,row_of,N,is_tv = K.titoli()
m = K.metadati(); TIT=m['TIT']

seeds = ['272418','31724','158373','94997','295778','60846','196950','35935','30669','246','213306','198178','94664','280049','42671','1100','4556','1087','42729']
serie = [f'tv:{s}' for s in seeds]
righe = np.array([row_of[k] for k in serie if k in row_of])
print('semi nel canone:', len(righe), '/', len(serie))
S = I.calcola_sim_affinity(righe, W)
np.set_printoptions(precision=3, suppress=True, linewidth=200)
print('\nmatrice affinità (coseno borse top-100): min=%.4f mediana=%.4f max=%.4f' % (S.min(), np.median(S), S.max()))
off = S - np.eye(len(righe))
mx = off.max(axis=1)
print('\nseme -> massima affinità con un altro seme (soglia micro_tau = 0.02):')
for i,k in enumerate([keys[r] for r in righe]):
    print(f'   {k:14s} {TIT[righe[i]][:34]:36s} max_sim={mx[i]:.4f} {"OK" if mx[i]>=0.02 else "<-- SCARTATO (isolato)"}')
print('\nscartati come isolati:', int((mx<0.02).sum()), 'su', len(righe))
micros, iso = I.micro_clustering(S, 0.02)
print('micro-cluster trovati:', [len(x) for x in micros], 'singleton/isolati:', len(iso))
