"""Il tema viene potato dal top-16, o era gia' assente nel top-100?"""
import os, sys
import numpy as np
import scipy.sparse as sp
sys.path.insert(0, '/app/services')
from graph import canon as K
import graph.interessi as I
from graph import provenance as PV

keys, row_of, N, is_tv = K.titoli()
kw_names, X = I._carica_tfidf_keywords()
W = I.carica_matrice_affinita(os.environ['YACA_VICINI_PATH']).tocsr()
Tr = PV.leggi(os.environ['YACA_TRANSIZIONE_PATH'])[0].tocsr()

norms = np.sqrt(np.asarray(X.multiply(X).sum(axis=1)).ravel()); norms[norms==0]=1.0
Xn = sp.diags(1.0/norms) @ X

rng = np.random.default_rng(7)
campione = rng.choice(N, size=300, replace=False)
TOP = 20
s100, s32, s16 = [], [], []
for r in campione:
    v = Xn.getrow(int(r))
    if v.nnz == 0: continue
    sims = (Xn @ v.T).toarray().ravel(); sims[r] = -1
    sem = set(np.argpartition(-sims, TOP)[:TOP].tolist())
    lo, hi = W.indptr[r], W.indptr[r+1]
    cols, vals = W.indices[lo:hi], W.data[lo:hi]
    c100 = set(cols.tolist())
    t32 = cols[np.argpartition(-vals, min(31, len(cols)-1))[:32]] if len(cols) > 32 else cols
    l16, h16 = Tr.indptr[r], Tr.indptr[r+1]
    c16 = set(Tr.indices[l16:h16].tolist())
    s100.append(len(sem & c100)/TOP); s32.append(len(sem & set(t32.tolist()))/TOP)
    s16.append(len(sem & c16)/TOP)
print(f"campione: {len(s100)} titoli · top-{TOP} vicini semantici (TF-IDF keyword)")
print(f"  quanti sopravvivono in vicini-top100 : {100*np.mean(s100):5.1f}%")
print(f"  quanti sopravvivono in pota-32       : {100*np.mean(s32):5.1f}%")
print(f"  quanti sopravvivono in pota-16 (servito): {100*np.mean(s16):5.1f}%")
print(f"  perdita attribuibile SOLO alla pota 16: {100*(np.mean(s32)-np.mean(s16)):5.1f} punti")
print(f"  perdita gia' presente nel top-100    : {100*(1-np.mean(s100)):5.1f} punti")
