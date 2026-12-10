"""La coesione interna delle righe servite: quanto i semi di una riga stanno davvero insieme."""
import json, os, sys
import numpy as np
sys.path.insert(0, '/app/services')
from graph import canon as K
import graph.interessi as I
from graph.runtime.engine import Engine
from graph import servizio as S

payloads = json.load(open('/tmp/payloads.json', encoding='utf-8'))
for pl in payloads.values():
    for s in pl['semi']:
        s.setdefault('key', f"{'tv' if s.get('medium')=='series' else 'movie'}:{s['tmdbId']}")
eng = Engine.carica_transizione(os.environ['YACA_TRANSIZIONE_PATH'])
W = I.carica_matrice_affinita(os.environ['YACA_VICINI_PATH'])
keys, row_of, N, is_tv = K.titoli(); TIT = K.metadati()['TIT']

print('%-58s %5s %9s %9s' % ('riga', 'semi', 'coesione', 'min coppia'))
for modo in ('film', 'serie'):
    st, res = S.esegui_scaffali(payloads[modo])
    for sh in res['scaffali']:
        membri = [f"{'tv' if x['medium']=='series' else 'movie'}:{x['tmdbId']}" for x in sh['semi_membri']]
        righe = [row_of[k] for k in membri if k in row_of]
        if len(righe) < 2:
            print('%-58s %5d %9s %9s' % (sh['nome_display'][:58], len(righe), '—', '—'))
            continue
        S_ = I.calcola_sim_affinity(np.array(righe), W)
        iu = np.triu_indices(len(righe), k=1)
        coppie = S_[iu]
        print('%-58s %5d %9.3f %9.3f' % (sh['nome_display'][:58], len(righe),
                                          float(np.mean(coppie)), float(np.min(coppie))))
