import sys, numpy as np, collections
sys.path.insert(0,'services')
from graph import canon as K
keys,row_of,N,is_tv = K.titoli()
m = K.metadati()
VOT=np.asarray(m['VOT'],float); VAVE=np.asarray(m['VAVE'],float); COLL=m.get('COLL'); TIT=m['TIT']; ANNO=m['ANNO']
v = VOT[VOT>0]; sv=np.sort(v)
t1=np.quantile(v,0.95)   # testa = top 5% per numero di voti
print('catalogo: N=%d, voti mediani=%.0f, soglia testa (top5%%)=%.0f' % (N, np.median(v), t1))
print()
for line in open('.scratch/grafo-cataloghi/shelves.txt', encoding='utf-8'):
    parts=line.rstrip('\n').split('\t')
    if parts[0]!='SHELF': continue
    cid, nome, titoli = parts[1], parts[2], parts[3].split(',')
    rows=[row_of[k] for k in titoli if k in row_of]
    tot=len(titoli)
    testa=int((VOT[rows]>=t1).sum()); coda=int((VOT[rows]<=np.quantile(v,0.25)).sum())
    coll=collections.Counter(int(COLL[r]) for r in rows if COLL is not None and COLL[r]>0)
    top_coll = coll.most_common(1)[0] if coll else (0,0)
    print(f'{cid}: {tot} titoli | voti mediani={np.median(VOT[rows]):.0f} (canone 60) | testa top5%={testa}/{tot} ({100*testa/tot:.0f}%) | coda={coda}/{tot} | vave mediano={np.median(VAVE[rows]):.1f}')
    print(f'   saga dominante: collection {top_coll[0]} con {top_coll[1]} titoli su {tot} ({100*top_coll[1]/tot:.0f}%)')
    print(f'   primi 10: ' + ', '.join(f'{TIT[r][:28]} ({int(ANNO[r]) if ANNO[r] else 0}, {int(VOT[r])}v)' for r in rows[:10]))
    print()
