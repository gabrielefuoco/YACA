"""Perche' la riga animazione non esce: i cluster ammissibili e quelli scelti."""
import json, os, sys
import numpy as np
sys.path.insert(0, '/app/services')
from graph import canon as K
import graph.interessi as I
from graph.runtime.engine import Engine
from graph.servizio import esegui_scaffali

payloads = json.load(open('/tmp/payloads.json', encoding='utf-8'))
for pl in payloads.values():
    for s in pl['semi']:
        s.setdefault('key', f"{'tv' if s.get('medium')=='series' else 'movie'}:{s['tmdbId']}")
eng = Engine.carica_transizione(os.environ['YACA_TRANSIZIONE_PATH'])
W = I.carica_matrice_affinita(os.environ['YACA_VICINI_PATH'])
keys, row_of, N, is_tv = K.titoli(); TIT = K.metadati()['TIT']

pl = payloads['film']; semi = pl['semi']
righe = np.array([row_of[s['key']] for s in semi])
eta = [s.get('eta_giorni') for s in semi]; plays = [float(s.get('plays', 1)) for s in semi]
elig = I.clusters(eng, righe=righe, medium=None, eta=eta, plays=plays, W_aff=W)
print(f"\nCLUSTER AMMISSIBILI: {len(elig)}")
for sh in elig:
    print(f"   [{sh.nome_fonte:16s}] {sh.nome[:40]:42s} size={sh.size} coesione={sh.consistenza:.3f} medium={sh.medium}")
    print(f"        membri: " + ' · '.join(TIT[righe[i]][:26] for i in sh.seeds_indices))
st, res = esegui_scaffali(pl)
print(f"\nRIGHE SERVITE: {len(res['scaffali'])}")
for sh in res['scaffali']:
    print(f"   [{sh['slot']}] {sh['nome_display'][:50]}  membri={len(sh['semi_membri'])} titoli={len(sh['titoli'])}")
