import json, sys
import numpy as np
sys.path.insert(0, 'services')
from graph import canon as K

A = json.load(open('.scratch/grafo-cataloghi/A3.json', encoding='utf-8'))
keys, row_of, N, is_tv = K.titoli()
m = K.metadati()
TIT = m['TIT']; VOT = np.asarray(m['VOT'], float); ANNO = m['ANNO']; COLL = m.get('COLL')
v = VOT[VOT > 0]; t1 = np.quantile(v, 0.95)

def info(key):
    r = row_of.get(key)
    if r is None:
        return {'k': key, 't': '?', 'a': 0, 'v': 0, 'testa': False}
    return {'k': key, 't': str(TIT[r]), 'a': int(ANNO[r]) if ANNO[r] else 0,
            'v': int(VOT[r]), 'testa': VOT[r] >= t1, 'coll': int(COLL[r]) if COLL is not None else 0}

def righe(res):
    return {s['catalog_id']: s for s in (res.get('scaffali') or [])}

for modo in ('generale', 'film', 'serie', 'anime', 'bambini'):
    p, d = A['prima'][modo]['res'], A['dopo'][modo]['res']
    sp, sd = p.get('statistiche', {}), d.get('statistiche', {})
    print('=' * 108)
    print(f'PROFILO {modo.upper()}   semi {sp.get("semi_coperti")}/{sp.get("semi_totali")} → {sd.get("semi_coperti")}/{sd.get("semi_totali")}'
          f'   righe {sp.get("righe")} → {sd.get("righe")}')
    rp, rd = righe(p), righe(d)
    if not rp and not rd:
        print('   nessuno scaffale (prima e dopo): il problema qui e\' il RECLUTAMENTO dei semi, non il ranking')
        continue
    for cid in rd:
        a, b = rp.get(cid), rd[cid]
        np_, nd = (a or {}).get('titoli') or [], b.get('titoli') or []
        ka = [x['key'] for x in np_]; kb = [x['key'] for x in nd]
        ia = [info(k) for k in ka]; ib = [info(k) for k in kb]
        entrati = [x for x in ib if x['k'] not in set(ka)]
        usciti = [x for x in ia if x['k'] not in set(kb)]
        print('\n' + '-' * 108)
        print(f'RIGA {cid} · "{b.get("nome_display")}" · fonte {b.get("nome_fonte")} · {len(kb)} titoli')
        if a is None:
            print('   (nuova: prima non esisteva)')
        def stat(nome, xs):
            if not xs: return
            testa = sum(1 for x in xs if x['testa'])
            coll = {}
            for x in xs[:20]:
                c = x.get('coll', 0)
                if c > 0: coll[c] = coll.get(c, 0) + 1
            mx = max(coll.values()) if coll else 0
            print(f'   {nome}: voti mediani {np.median([x["v"] for x in xs]):7.0f} · nel top-5% per voti {testa:2d}/{len(xs)} '
                  f'({100*testa/len(xs):3.0f}%) · max titoli della stessa saga nei primi 20: {mx}')
        stat('PRIMA', ia); stat('DOPO ', ib)
        if entrati or usciti:
            print(f'   cambiati: {len(usciti)} usciti, {len(entrati)} entrati')
        print('   PRIMA (primi 8):', ' · '.join(f'{x["t"]} ({x["a"]})' for x in ia[:8]))
        print('   DOPO  (primi 8):', ' · '.join(f'{x["t"]} ({x["a"]})' for x in ib[:8]))
    mancanti = [c for c in rp if c not in rd]
    for c in mancanti:
        print('\n   RIGA SCOMPARSA:', c, '·', rp[c].get('nome_display'))
