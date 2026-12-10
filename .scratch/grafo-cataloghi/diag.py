"""DIAGNOSTICO: chi entra nei cluster, chi viene buttato, chi domina, e quanto fa il cross-medium."""
import json, os, sys
import numpy as np
sys.path.insert(0, '/app/services')
from graph import canon as K, camminata as cam, parametri as P
import graph.interessi as I
from graph.runtime.engine import Engine

payloads = json.load(open('/tmp/payloads.json', encoding='utf-8'))
eng = Engine.carica_transizione(os.environ.get('YACA_TRANSIZIONE_PATH'))
W = I.carica_matrice_affinita(os.environ.get('YACA_VICINI_PATH'))
keys, row_of, N, is_tv = K.titoli()
m = K.metadati(); TIT = m['TIT']; VOT = np.asarray(m['VOT'], float); NEP = np.asarray(m['NEP'], float)

def nome(chiave):
    r = row_of.get(chiave)
    return f"{TIT[r]} ({int(VOT[r])}v)" if r is not None else chiave

def pesi_interessi(righe, semi):
    """Replica esatta di `interessi.scaffali`: NON usa il tipo, solo plays/nep. Vedi la nota nel report."""
    plays = np.array([float(s.get('plays', 1.0)) for s in semi], dtype=np.float32)
    nep = eng.nep[righe] if len(eng.nep) else np.ones(len(righe))
    is_tv_ = np.array([k.startswith('tv:') for k in [keys[r] for r in righe]])
    return np.where(is_tv_ & (nep > 1.0), 1.0 + 2.0 * np.minimum(plays / nep, 1.0), np.minimum(plays, 3.0))

for modo in ('film', 'serie', 'generale'):
    pl = payloads[modo]
    semi = pl['semi']
    righe = np.array([row_of[f"{'tv' if s['medium']=='series' else 'movie'}:{s['tmdbId']}"] for s in semi])
    print('\n' + '#' * 100)
    print(f"# PROFILO {modo.upper()} · {len(semi)} semi · medium={pl['medium']} · opzioni={pl['opzioni']}")
    print('#' * 100)
    w = pesi_interessi(righe, semi)
    print('\n-- SEMI, nell\'ordine in cui arrivano (peso = quello che il motore usa DAVVERO) --')
    for i, s in enumerate(semi):
        print(f"   {i:2d}. {nome(f'{chr(116)+chr(118) if s[chr(109)+chr(101)+chr(100)+chr(105)+chr(117)+chr(109)]==chr(115)+chr(101)+chr(114)+chr(105)+chr(101)+chr(115) else chr(109)+chr(111)+chr(118)+chr(105)+chr(101)}:{s[chr(116)+chr(109)+chr(100)+chr(98)+chr(73)+chr(100)]}'):52s} tipo={s.get('tipo','?'):8s} plays={float(s.get('plays',1)):5.1f} peso={w[i]:.2f}")

    S = I.calcola_sim_affinity(righe, W)
    micros, iso = I.micro_clustering(S, 0.02)
    raw = I.macro_merge(eng, righe, micros, tau=0.03)
    print(f'\n-- AFFINITA\' (coseno delle borse top-100) · micro-cluster={[len(x) for x in micros]} · isolati={len(iso)} · macro={[len(x) for x in raw]} --')
    for i in range(len(semi)):
        vicini = np.argsort(-(S[i] - np.eye(len(semi))[i]))[:3]
        print(f"   {i:2d}. max_sim={np.max(S[i]-np.eye(len(semi))[i]):.4f}  più simile a: "
              + ', '.join(f"{semi[j]['tmdbId']} ({S[i][j]:.3f})" for j in vicini if S[i][j] > 0.001))

    elig = I.clusters(eng, righe=righe, medium=None, eta=[float(s.get('eta_giorni', float('nan'))) if s.get('eta_giorni') is not None else float('nan') for s in semi],
                      plays=[float(s.get('plays',1)) for s in semi], W_aff=W)
    coperti = set()
    print(f'\n-- SCAFFALI AMMISSIBILI (dopo floor adattivo e regola del non-nominabile): {len(elig)} --')
    for sh in elig:
        coperti |= set(sh.seeds_indices)
        print(f"   [{sh.nome_fonte:15s}] {sh.nome[:44]:46s} size={sh.size:2d} conf={sh.confidenza:.2f} medium={sh.medium}")
        for idx in sh.seeds_indices:
            print(f"        · {nome(keys[righe[idx]]):48s} peso={w[idx]:.2f}")
    print(f'\n-- SEMI IGNORATI: {len(righe)-len(coperti)}/{len(righe)} --')
    for i in range(len(righe)):
        if i not in coperti:
            print(f"   PERSO {nome(keys[righe[i]]):52s} peso={w[i]:.2f} (cluster troppo piccolo: floor={I.calcola_adaptive_floor(len(coperti))})")
