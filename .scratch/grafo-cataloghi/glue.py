"""Cosa tiene insieme una riga: regista dominante, saga, keyword condivise."""
import json, os, sys
from collections import Counter
import numpy as np
sys.path.insert(0, '/app/services')
from graph import canon as K
import graph.interessi as I

keys, row_of, N, is_tv = K.titoli(); m = K.metadati()
TIT = m['TIT']; COLL = m.get('COLL'); DIR = m.get('DIR')
kw_names, X = I._carica_tfidf_keywords()
# nomi dei registi: dal build c'e' un map? proviamo con i crediti nei metadati (no). Uso l'id.
righe = json.load(open('/tmp/righe.json', encoding='utf-8'))
for r in righe:
    idx = [row_of[k] for k in r['titoli'] if k in row_of][:20]
    if not idx: continue
    coll = Counter(int(COLL[i]) for i in idx if COLL is not None and COLL[i] > 0)
    dirs = Counter(int(DIR[i]) for i in idx if DIR is not None and DIR[i] > 0)
    kws = Counter()
    for i in idx:
        for c in X.indices[X.indptr[i]:X.indptr[i+1]]:
            kws[kw_names[c]] += 1
    top_kw = [(k, v) for k, v in kws.most_common(40) if v >= max(3, int(0.3 * len(idx)))][:5]
    print(f"\nRIGA: {r['nome'][:58]}")
    print(f"   regista dominante: id={dirs.most_common(1)[0][0] if dirs else '-'} "
          f"con {dirs.most_common(1)[0][1] if dirs else 0}/{len(idx)} titoli"
          f"   (secondo: {dirs.most_common(3)[1][1] if len(dirs) > 1 else 0})")
    print(f"   saga dominante: id={coll.most_common(1)[0][0] if coll else '-'} "
          f"con {coll.most_common(1)[0][1] if coll else 0}/{len(idx)}")
    print(f"   keyword condivise (>=30% dei titoli): " + (', '.join(f'{k}({v})' for k, v in top_kw) or 'nessuna'))
