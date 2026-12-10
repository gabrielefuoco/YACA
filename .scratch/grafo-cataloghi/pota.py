"""Dove stanno i vicini 'di tema' di Oppenheimer rispetto al taglio top-16?"""
import os, sys
import numpy as np
sys.path.insert(0, '/app/services')
from graph import canon as K
import graph.interessi as I
from graph import provenance as PV

keys, row_of, N, is_tv = K.titoli(); TIT = K.metadati()['TIT']
kw_names, X = I._carica_tfidf_keywords()
W = I.carica_matrice_affinita(os.environ['YACA_VICINI_PATH']).tocsr()
GUERRA = {'world war ii', 'world war i', 'atomic bomb', 'manhattan project', 'war', 'nuclear',
          'vietnam war', 'battle', 'military', 'nazi', 'holocaust'}

def kws(r):
    return {kw_names[c] for c in X.indices[X.indptr[r]:X.indptr[r+1]]}

for chiave in ('movie:872585', 'tv:272418'):
    r = row_of[chiave]
    s, e = W.indptr[r], W.indptr[r+1]
    vic = W.indices[s:e]; pes = W.data[s:e]
    o = np.argsort(-pes)
    vic, pes = vic[o], pes[o]
    print(f"\n=== {TIT[r]} — {len(vic)} vicini nella matrice top-100, ordinati per peso ===")
    tema = [i for i, v in enumerate(vic) if kws(v) & GUERRA] if chiave == 'movie:872585' else \
           [i for i, v in enumerate(vic) if kws(v) & {'middle ages (476-1453)', '11th century', 'robin hood', 'knights'}]
    print(f"   vicini 'di tema': {len(tema)} su {len(vic)} · posizioni (rango): {tema[:12]}")
    print(f"   primi 10 per peso:")
    for i in range(min(10, len(vic))):
        t = '  <<< tema' if i in tema else ''
        print(f"      #{i:2d} w={pes[i]:.4f}  {TIT[vic[i]][:36]:38s}{t}")
    if tema:
        print(f"   il primo 'di tema' è al rango #{tema[0]} — il taglio top-16 {'lo tiene' if tema[0] < 16 else 'lo BUTTA'}")
