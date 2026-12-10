"""Le righe che vedresti, con i titoli. Stesso profilo, due motori."""
import json, os, sys
import numpy as np
sys.path.insert(0, '/app/services')
from graph import canon as K
import graph.interessi as I
from graph.servizio import esegui_scaffali

payloads = json.load(open('/tmp/payloads.json', encoding='utf-8'))
for pl in payloads.values():
    for s in pl['semi']:
        s.setdefault('key', f"{'tv' if s.get('medium')=='series' else 'movie'}:{s['tmdbId']}")
keys, row_of, N, is_tv = K.titoli(); TIT = K.metadati()['TIT']
W = I.carica_matrice_affinita(os.environ['YACA_VICINI_PATH'])

for modo in ('film', 'serie'):
    st, res = esegui_scaffali(payloads[modo])
    print('\n' + '#' * 92)
    print(f"# {modo.upper()} — {len(res['scaffali'])} righe, {res['statistiche']['semi_coperti']}/{res['statistiche']['semi_totali']} semi usati")
    print('#' * 92)
    for sh in res['scaffali']:
        membri = [f"{'tv' if m['medium']=='series' else 'movie'}:{m['tmdbId']}" for m in sh['semi_membri']]
        rr = [row_of[k] for k in membri if k in row_of]
        coppia = None
        if len(rr) >= 2:
            S = I.calcola_sim_affinity(np.array(rr), W)
            iu = np.triu_indices(len(rr), k=1)
            coppia = float(S[iu].min())
        stato = '' if coppia is None else (f'  [coppia peggiore {coppia:.2f}]' if coppia < 0.05 else f'  [coesa: min {coppia:.2f}]')
        print(f"\n [{sh['slot']}] {sh['nome_display']}{stato}")
        if membri:
            print(f"     da: " + ' · '.join(TIT[row_of[k]][:30] for k in membri if k in row_of))
        print('     ' + ' · '.join(TIT[row_of[t['key']]][:30] for t in sh['titoli'][:7] if t['key'] in row_of))
