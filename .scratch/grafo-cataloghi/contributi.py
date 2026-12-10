"""Chi contribuisce davvero: per ogni seme, dove finisce e quanta massa porta. E i tre casi dubbi."""
import json, os, sys
import numpy as np
sys.path.insert(0, '/app/services')
from graph import canon as K, parametri as P
import graph.interessi as I
from graph.runtime.engine import Engine
from graph import servizio as S

payloads = json.load(open('/tmp/payloads.json', encoding='utf-8'))
for _pl in payloads.values():          # normalizza: le chiavi arrivano come tmdbId + medium
    for _s in _pl['semi']:
        _s.setdefault('key', f"{'tv' if _s.get('medium') == 'series' else 'movie'}:{_s['tmdbId']}")
eng = Engine.carica_transizione(os.environ['YACA_TRANSIZIONE_PATH'])
W = I.carica_matrice_affinita(os.environ['YACA_VICINI_PATH'])
keys, row_of, N, is_tv = K.titoli()
m = K.metadati(); TIT = m['TIT']; VOT = np.asarray(m['VOT'], float); ANNO = m['ANNO']
kw_names, X_kw = I._carica_tfidf_keywords() if I._carica_tfidf_keywords() is not None else ([], None)

def nome(k):
    r = row_of.get(k)
    return f"{TIT[r]} ({int(ANNO[r]) if ANNO[r] else 0})" if r is not None else k

def kws(k):
    r = row_of.get(k)
    if r is None or X_kw is None: return set()
    s, e = X_kw.indptr[r], X_kw.indptr[r + 1]
    return {kw_names[c] for c in X_kw.indices[s:e]}

GUERRA = {'war', 'world war ii', 'world war i', 'vietnam war', 'war film', 'second world war',
          'military', 'army', 'soldier', 'battle', 'cold war', 'nuclear war', 'iraq war'}

def massa_per_seme(semi, medium, titoli_riga):
    """Quanta massa di ogni seme singolo finisce nei titoli della riga (PPR lineare nel restart)."""
    out = []
    for s in semi:
        r = eng.raccomanda([{'key': s['key'], 'tipo': s.get('tipo', 'watched'), 'plays': s.get('plays', 1)}],
                           cap=N, medium=medium, esclusi=[])
        v = np.zeros(N)
        for x in r: v[row_of[x['key']]] = x['punteggio']
        out.append(float(v[titoli_riga].sum()))
    tot = sum(out)
    return [o / tot if tot > 0 else 0.0 for o in out]

report = {}
for modo in ('film', 'serie'):
    pl = payloads[modo]
    semi, medium = pl['semi'], pl['medium']
    st, res = S.esegui_scaffali(pl)
    righe = res['scaffali']
    in_riga = {}
    for s in righe:
        for mem in s['semi_membri']:
            in_riga[f"{'tv' if mem['medium']=='series' else 'movie'}:{mem['tmdbId']}"] = s['nome_display']
    print('\n' + '=' * 108)
    print(f"PROFILO {modo.upper()} · {len(semi)} semi · {len(righe)} righe · coperti {res['statistiche']['semi_coperti']}/{res['statistiche']['semi_totali']}")
    print('=' * 108)
    for s in righe:
        tit_idx = np.array([row_of[t['key']] for t in s['titoli'] if t['key'] in row_of])
        membri = [f"{'tv' if x['medium']=='series' else 'movie'}:{x['tmdbId']}" for x in s['semi_membri']]
        semi_riga = [x for x in semi if x['key'] in membri] or semi
        quote = massa_per_seme(semi_riga, s['medium'], tit_idx)
        print(f"\n  RIGA [{s['slot']}] {s['nome_display'][:56]}")
        print(f"     {len(tit_idx)} titoli · voti mediani {np.median(VOT[tit_idx]):.0f} · primo: {TIT[tit_idx[0]] if len(tit_idx) else '—'}")
        for x, q in sorted(zip(semi_riga, quote), key=lambda z: -z[1]):
            print(f"     {100*q:5.1f}%  {x.get('tipo','?'):8s}  {nome(x['key'])[:52]}")
    print('\n  SEMI CHE NON COMPAIONO IN NESSUNA RIGA:')
    for x in semi:
        if x['key'] not in in_riga:
            print(f"     MANCA  {x.get('tipo','?'):8s}  {nome(x['key'])[:56]}")
    report[modo] = {'righe': [(s['nome_display'], s['semi_membri']) for s in righe],
                    'mancanti': [x['key'] for x in semi if x['key'] not in in_riga]}

# aggregato per TIPO su tutti i modi (film + serie), dedup per chiave
print('\n' + '=' * 108)
print('CONTRIBUTO PER TIPO DI SEGNALE (film + serie)')
print('=' * 108)
visti = {}
for modo in ('film', 'serie'):
    in_riga = set()
    for nome_r, membri in report[modo]['righe']:
        for mem in membri:
            in_riga.add(f"{'tv' if mem['medium']=='series' else 'movie'}:{mem['tmdbId']}")
    for x in payloads[modo]['semi']:
        visti.setdefault(x['key'], {'tipo': x.get('tipo', '?'), 'ok': False, 'modo': modo})
        if x['key'] in in_riga:
            visti[x['key']]['ok'] = True
per_tipo = {}
for k, d in visti.items():
    t = d['tipo']
    per_tipo.setdefault(t, [0, 0])
    per_tipo[t][0] += 1
    per_tipo[t][1] += 1 if d['ok'] else 0
for t in ('loved', 'liked', 'watched', 'library'):
    if t in per_tipo:
        n, ok = per_tipo[t]
        print(f"  {t:8s} {n:2d} semi · in una riga {ok:2d} ({100*ok/n:3.0f}%) · fuori {n-ok:2d}")

# il filo della GUERRA: i vicini di Oppenheimer e Avatar parlano di guerra?
print('\n' + '=' * 108)
print('IL FILO CHE IL GRAFO NON HA SEGUITO: «guerra» nei tre semi blockbuster')
print('=' * 108)
for chiave in ('movie:872585', 'movie:76600', 'movie:83533'):
    r = row_of[chiave]
    s, e = W.indptr[r], W.indptr[r + 1]
    vic = W.indices[s:e]; pes = W.data[s:e]
    ordine = np.argsort(-pes)
    guerra = [v for v in vic[ordine] if kws(keys[v]) & GUERRA]
    print(f"  {nome(chiave):34s} vicini top-100 con keyword di guerra: {len(guerra):2d}/100")
    print('     ', ', '.join(TIT[v][:26] for v in guerra[:6]) or '—')
print('\n  E nella riga servita?')
for chiave in ('movie:872585',):
    riga = [r for r in eng.raccomanda([{'key': chiave, 'tipo': 'liked'}], cap=20, medium='movie')][:20]
    con_guerra = [x for x in riga if kws(x['key']) & GUERRA]
    print(f"     semi {nome(chiave)} → top-20 con keyword di guerra: {len(con_guerra)}/20")
