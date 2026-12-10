import json, sys
from collections import Counter
sys.path.insert(0, '/app/services')
from graph import canon as K
import graph.interessi as I
keys, row_of, N, is_tv = K.titoli(); m = K.metadati()
TIT = m['TIT']; DIR = m.get('DIR'); COLL = m.get('COLL')
kw_names, X = I._carica_tfidf_keywords()
righe = json.load(open('/tmp/righe.json', encoding='utf-8'))
r = next(x for x in righe if 'Oppenheimer' in x['nome'])
idx = [row_of[k] for k in r['titoli'] if k in row_of][:20]
print(f"riga: {r['nome'][:50]} · {len(idx)} titoli")
for i in idx[:12]:
    print(f"   {TIT[i][:34]:36s} DIR={int(DIR[i]) if DIR is not None else '-'}  COLL={int(COLL[i]) if COLL is not None else '-'}")
print('\nconteggio DIR sui primi 20:', Counter(int(DIR[i]) for i in idx if DIR is not None and DIR[i] > 0).most_common(4))
print('indici delle righe:', idx[:5], '...')
