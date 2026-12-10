import json, os, sys
import numpy as np
sys.path.insert(0, '/app/services')
from graph import canon as K, parametri as P
import graph.interessi as I
from graph.runtime.engine import Engine
payloads = json.load(open('/tmp/payloads.json', encoding='utf-8'))
eng = Engine.carica_transizione(os.environ['YACA_TRANSIZIONE_PATH'])
W = I.carica_matrice_affinita(os.environ['YACA_VICINI_PATH'])
keys, row_of, N, is_tv = K.titoli(); m=K.metadati(); TIT=m['TIT']
pl = payloads['film']; semi = pl['semi']
righe = np.array([row_of[f"movie:{s['tmdbId']}"] for s in semi])
plays = [float(s.get('plays',1)) for s in semi]; eta=[s.get('eta_giorni') for s in semi]
elig = I.clusters(eng, righe=righe, medium=None, eta=eta, plays=plays, W_aff=W)
cov=set()
for sh in elig: cov |= set(sh.seeds_indices)
res = [i for i in range(len(righe)) if i not in cov]
print('eligibili', len(elig), 'coperti', len(cov), 'residui', len(res), '-> indici', res)
rr = righe[res]
S = I.calcola_sim_affinity(rr, W)
micros, iso = I.micro_clustering(S, 0.02)
print('residui: micro', [len(x) for x in micros], 'isolati', len(iso))
raw = I.macro_merge(eng, rr, micros, tau=0.03) if micros else []
print('macro', [len(x) for x in raw])
out = I.clusters(eng, righe=rr, medium='movie', eta=[eta[i] for i in res], plays=[plays[i] for i in res], W_aff=W, floor_min=2)
print('clusters residui ->', len(out))
for sh in out: print('   ', sh.nome, sh.size, sh.seeds_indices)
