"""L'affinità SEMANTICA (keyword TMDB) separa i casi come li separa il proprietario?"""
import json, os, sys
import numpy as np
import scipy.sparse as sp
sys.path.insert(0, '/app/services')
from graph import canon as K
import graph.interessi as I
from graph.runtime.engine import Engine

keys, row_of, N, is_tv = K.titoli(); TIT = K.metadati()['TIT']
kw_names, X = I._carica_tfidf_keywords()
print(f"matrice keyword: {X.shape[0]} titoli x {X.shape[1]} keyword (nnz {X.nnz:,})")

# normalizza le righe: coseno
norms = np.sqrt(np.asarray(X.multiply(X).sum(axis=1)).ravel()); norms[norms == 0] = 1.0
Xn = sp.diags(1.0 / norms) @ X

def sem(chiavi):
    rr = [row_of[k] for k in chiavi if k in row_of]
    S = (Xn[rr] @ Xn[rr].T).toarray()
    return S, rr

def coppie(nome, a, b):
    S, rr = sem([a, b])
    print(f"  {nome:34s} sem={S[0,1]:.3f}")

print('\n--- le coppie che hai giudicato ---')
coppie('AHX / Léon (buona)', 'movie:73', 'movie:101')
coppie('HP / LotR (plausibile)', 'movie:671', 'movie:120')
coppie('Robin Hood / Alex Cross (NO)', 'tv:272418', 'tv:213306')
coppie('Oppenheimer / Avatar 2 (mah)', 'movie:872585', 'movie:76600')
coppie('Oppenheimer / Infinity War', 'movie:872585', 'movie:299536')
print('\n--- coppie che devono restare alte ---')
coppie('La tomba / Paprika', 'movie:12477', 'movie:4977')
coppie('Flow / Il robot', 'movie:823219', 'movie:1184918')

# i vicini SEMANTICI di Oppenheimer: seguono la guerra?
print('\n--- i 12 vicini più simili a Oppenheimer per keyword ---')
r = row_of['movie:872585']
sim = (Xn @ Xn[r].T).toarray().ravel()
sim[r] = -1
ordine = np.argsort(-sim)[:12]
for v in ordine:
    kws = ', '.join(kw_names[c] for c in X.indices[X.indptr[v]:X.indptr[v+1]][:6])
    print(f"   {sim[v]:.3f}  {TIT[v][:38]:40s} {kws[:72]}")

print('\n--- e i vicini SEMANTICI di Robin Hood ---')
r = row_of['tv:272418']
sim = (Xn @ Xn[r].T).toarray().ravel(); sim[r] = -1
sim[is_tv == False] = -1
for v in np.argsort(-sim)[:8]:
    kws = ', '.join(kw_names[c] for c in X.indices[X.indptr[v]:X.indptr[v+1]][:6])
    print(f"   {sim[v]:.3f}  {TIT[v][:38]:40s} {kws[:72]}")
