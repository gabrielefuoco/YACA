"""Chi domina la riga: scomposizione esatta della massa PPR per seme.

La camminata e' lineare nel restart: r(w) = sum_j w_j * r(e_j). Quindi la massa che ogni seme porta
dentro i titoli serviti si misura esattamente, senza approssimazioni.
"""
import json, os, sys
import numpy as np
sys.path.insert(0, '/app/services')
from graph import canon as K
import graph.interessi as I
from graph.runtime.engine import Engine

payloads = json.load(open('/tmp/payloads.json', encoding='utf-8'))
eng = Engine.carica_transizione(os.environ['YACA_TRANSIZIONE_PATH'])
W = I.carica_matrice_affinita(os.environ['YACA_VICINI_PATH'])
keys, row_of, N, is_tv = K.titoli(); m = K.metadati(); TIT = m['TIT']; VOT = np.asarray(m['VOT'], float)

for modo in ('film', 'serie'):
    pl = payloads[modo]; semi = pl['semi']
    righe = np.array([row_of[f"{'tv' if s['medium']=='series' else 'movie'}:{s['tmdbId']}"] for s in semi])
    plays = np.array([float(s.get('plays', 1.0)) for s in semi], dtype=np.float32)
    is_tv_ = np.array([keys[r].startswith('tv:') for r in righe])
    w = np.where(is_tv_ & (eng.nep[righe] > 1.0), 1.0 + 2.0*np.minimum(plays/eng.nep[righe], 1.0), np.minimum(plays, 3.0))
    elig = I.clusters(eng, righe=righe, medium=None, eta=[s.get('eta_giorni') for s in semi], plays=plays, W_aff=W)
    print('\n' + '=' * 96)
    print(f'PROFILO {modo.upper()} — chi domina dentro ogni riga')
    for sh in elig:
        idx = sh.seeds_indices
        batch = [[{'key': keys[righe[i]], 'tipo': 'watched', 'peso': float(w[i])} for i in idx]]
        recs = eng.raccomanda_multi(batch, cap=60, medium=sh.medium, esclusi=set(keys[righe[i]] for i in idx))[0]
        titoli = [row_of[x['key']] for x in recs]
        # massa di ogni seme SINGOLO sopra i titoli serviti
        singole = []
        for i in idx:
            r = eng.raccomanda([{'key': keys[righe[i]], 'tipo': 'watched', 'peso': 1.0}],
                               cap=N, medium=sh.medium, esclusi=set(keys[righe[i]] for i in idx))
            v = np.zeros(N); 
            for x in r: v[row_of[x['key']]] = x['punteggio']
            singole.append(float(v[titoli].sum()))
        singole = np.array(singole); quota = 100.0 * singole / singole.sum()
        print(f'\n  RIGA "{sh.nome[:44]}" ({len(idx)} semi, {len(titoli)} titoli)')
        for k in np.argsort(-quota):
            r = righe[idx[k]]
            print(f'    {quota[k]:5.1f}%  {TIT[r][:44]:46s} peso={w[idx[k]]:.2f} voti={int(VOT[r]):6d} '
                  f'| top5: {", ".join(TIT[titoli[q]][:22] for q in range(5))}')
            break
        for k in np.argsort(-quota)[1:]:
            r = righe[idx[k]]
            print(f'    {quota[k]:5.1f}%  {TIT[r][:44]:46s} peso={w[idx[k]]:.2f} voti={int(VOT[r]):6d}')
