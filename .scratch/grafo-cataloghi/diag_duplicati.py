"""Perche' il 45% dei profili ha due righe con lo stesso nome: ridondanza o etichette larghe?"""
import glob, os, sys
from collections import Counter, defaultdict
import numpy as np
sys.path.insert(0, '/app/services')
from graph import canon as K, parametri as P
import graph.interessi as I
from graph.runtime.engine import Engine
import pathlib

TR = os.environ.get('TRAKT_DIR', '/trakt')
K.TK = pathlib.Path(TR)
eng = Engine.carica_transizione(os.environ['YACA_TRANSIZIONE_PATH'])
W = I.carica_matrice_affinita(os.environ['YACA_VICINI_PATH'])
keys, row_of, N, is_tv = K.titoli()

def rbo_top(a, b, p=0.85):
    if not a or not b: return 0.0
    k = min(len(a), len(b)); sa, sb = set(), set(); ov = 0; acc = 0.0; norm = 0.0; w = 1.0
    for d in range(1, k+1):
        ia, ib = a[d-1], b[d-1]
        if ia == ib: ov += 1
        else:
            if ia in sb: ov += 1
            if ib in sa: ov += 1
        sa.add(ia); sb.add(ib); acc += w*(ov/d); norm += w; w *= p
    return acc/norm if norm else 0.0

files = sorted(glob.glob(TR + '/show-*.json'))
np.random.default_rng(20261208).shuffle(files)
risultati = []
for f in files[:200]:
    u = os.path.basename(f)[len('show-'):-len('.json')]
    ch, righe, plays, eta = K.storia_trakt(u, ordine='cronologico')
    if len(righe) < int(P.BANCO_MIN_TITOLI): continue
    per_utente = []
    for med, mask in (('movie', ~is_tv), ('series', is_tv)):
        idx = np.flatnonzero(mask[righe])
        if len(idx) < 4: continue
        taglio = max(2, int(len(idx)*float(P.TAGLIO_TEMPORALE)))
        seme = [{'key': keys[righe[i]], 'plays': float(plays[i]), 'tipo': 'watched'} for i in idx[:taglio]]
        try:
            shs = I.scaffali(eng, seme, n=16, medium=med, W_aff=W, cap=20, cand_cap=20,
                             esclusi=[keys[righe[i]] for i in idx])
        except Exception:
            continue
        per_utente.extend(shs)
    if per_utente: risultati.append(per_utente)
    if len(risultati) >= int(os.environ.get("UTENTI","60")): break

print(f"utenti valutati: {len(risultati)}")
rbo_c, f_c = [], Counter()
nomi_c = Counter(); stesso_med = 0; tot = 0
for shs in risultati:
    by = defaultdict(list)
    for sh in shs: by[sh.nome_display or sh.nome].append(sh)
    for nome, grp in by.items():
        if len(grp) < 2: continue
        nomi_c[nome] += 1
        for i in range(len(grp)):
            for j in range(i+1, len(grp)):
                a, b = grp[i], grp[j]; tot += 1
                if a.medium == b.medium: stesso_med += 1
                f_c[tuple(sorted((a.nome_fonte, b.nome_fonte)))] += 1
                ka = tuple(t['key'] for t in a.titoli[:20]); kb = tuple(t['key'] for t in b.titoli[:20])
                rbo_c.append(rbo_top(ka, kb))
arr = np.array(rbo_c)
print(f"coppie omonime: {tot} · stesso medium: {100*stesso_med/max(tot,1):.1f}%")
print(f"RBO mediana fra le coppie omonime: {np.median(arr):.3f}")
print(f"coppie con RBO >= 0.25: {100*float((arr>=0.25).mean()):.1f}%   (soglia del Senior: 40%)")
print(f"coppie con RBO >= 0.45 (ACCORPA_RBO_HARD): {100*float((arr>=0.45).mean()):.1f}%")
print(f"fonti delle coppie: {f_c.most_common(5)}")
print(f"nomi piu' duplicati: {nomi_c.most_common(8)}")
