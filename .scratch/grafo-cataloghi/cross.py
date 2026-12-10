"""Quanto contribuisce il cross-medium: i ratio delle controparti sulle righe servite."""
import json, os, sys
import numpy as np
sys.path.insert(0, '/app/services')
from graph import canon as K
import graph.interessi as I
from graph.runtime.engine import Engine

payloads = json.load(open('/tmp/payloads.json', encoding='utf-8'))
eng = Engine.carica_transizione(os.environ['YACA_TRANSIZIONE_PATH'])
W = I.carica_matrice_affinita(os.environ['YACA_VICINI_PATH'])
keys, row_of, N, is_tv = K.titoli()
m = K.metadati(); TIT = m['TIT']; VOT = np.asarray(m['VOT'], float); NEP = m['NEP']

for modo in ('generale', 'serie'):
    pl = payloads[modo]
    semi = pl['semi']; med = pl['medium']
    righe = np.array([row_of[f"{'tv' if s['medium']=='series' else 'movie'}:{s['tmdbId']}"] for s in semi])
    plays = np.array([float(s.get('plays', 1.0)) for s in semi], dtype=np.float32)
    sag = [s.get('eta_giorni') for s in semi]
    eta = [float(x) if x is not None else float('nan') for x in sag]
    elig = I.clusters(eng, righe=righe, medium=None, eta=eta, plays=plays, W_aff=W)
    print(f'\n=== {modo.upper()} ({len(righe)} semi, medium={med}) — controparti delle {len(elig)} righe ammissibili')
    for sh in elig:
        idx = sh.seeds_indices
        is_tv_ = np.array([keys[righe[i]].startswith('tv:') for i in idx])
        pesi = np.where(is_tv_ & (eng.nep[righe[idx]] > 1.0),
                        1.0 + 2.0*np.minimum(plays[idx]/eng.nep[righe[idx]], 1.0),
                        np.minimum(plays[idx], 3.0))
        batch = [[{'key': keys[righe[i]], 'tipo': 'watched', 'peso': float(pesi[j])} for j, i in enumerate(idx)]]
        out = eng.raccomanda_multi(batch, cap=60, medium=None, esclusi=set(keys[righe[i]] for i in idx))
        tutti = out[0]
        prim = [x for x in tutti if x['medium'] == sh.medium][:1]
        altri = [x for x in tutti if x['medium'] != sh.medium][:1]
        t1p = prim[0]['punteggio'] if prim else 0.0
        t1c = altri[0]['punteggio'] if altri else 0.0
        ratio = (t1c / t1p * 100.0) if t1p > 0 else 0.0
        ok = 'AMMESSA' if ratio >= 2.5 else 'scartata'
        print(f"   {sh.nome[:36]:38s} size={sh.size:2d} | top1 {sh.medium:6s}={t1p:.2e}  altro medium={t1c:.2e}"
              f"  ratio={ratio:6.2f}%  (soglia 2.5%) -> {ok}")
        if altri:
            r = row_of[altri[0]['key']]
            print(f"        sarebbe entrata: {TIT[r]} ({int(VOT[r])}v)")
    # e quanto vale il cross-medium nei titoli serviti: quanti film escono da semi serie?
    print(f'\n   composizione dei titoli serviti da semi {med}:')
    for sh in elig[:3]:
        idx = sh.seeds_indices
        pesi = np.ones(len(idx))
        batch = [[{'key': keys[righe[i]], 'tipo': 'watched', 'peso': 1.0} for i in idx]]
        out = eng.raccomanda_multi(batch, cap=60, medium=sh.medium, esclusi=set(keys[righe[i]] for i in idx))
        print(f"      {sh.nome[:30]:32s} -> {len(out[0])} titoli, medium={sh.medium}")
