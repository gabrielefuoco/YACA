import sys, numpy as np
sys.path.insert(0,'services')
from graph import canon as K
from graph.runtime.engine import Engine
import graph.interessi as I

eng = Engine.carica_transizione('services/graph/data/v46-transizione/transizione-pota16.npz')
W = I.carica_matrice_affinita('services/graph/data/v46-vicini100/vicini-top100.npz')
keys,row_of,N,is_tv = K.titoli(); m=K.metadati(); TIT=m['TIT']
serie = ['tv:'+s for s in ['272418','31724','158373','94997','295778','60846','196950','35935','30669','246','213306','198178','94664','280049','42671','1100','4556','1087','42729']]
righe = [row_of[k] for k in serie]
sh = I.clusters(eng, righe=np.array(righe), medium=None, W_aff=W)
print('scaffali ammissibili:', len(sh))
cov=set()
for s in sh:
    names=[TIT[righe[i]] for i in s.seeds_indices]
    cov |= set(s.seeds_indices)
    print(f'  [{s.nome_fonte:16s}] {s.nome[:46]:48s} size={s.size:2d} conf={s.confidenza:.2f}  membri: {", ".join(x[:22] for x in names)}')
print('\nsemi coperti: %d/%d' % (len(cov), len(righe)))
print('semi PERSI:')
for i,r in enumerate(righe):
    if i not in cov: print('   ', keys[r], TIT[r])
