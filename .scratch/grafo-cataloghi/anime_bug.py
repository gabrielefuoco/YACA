"""Quanti film sono marcati ANIME per collisione di id con una SERIE anime?"""
import json, os, sys
import numpy as np
sys.path.insert(0, '/app/services')
from graph import canon as K
keys, row_of, N, is_tv = K.titoli(); m = K.metadati()
ANIME = m['ANIME']; TIT = m['TIT']; ANNO = m['ANNO']

lista = json.load(open('/anime-list.json', encoding='utf-8'))
mov, tv, altro = set(), set(), 0
for v in (lista if isinstance(lista, list) else []):
    if not isinstance(v, dict): continue
    t = str(v.get('type') or '').upper()
    ids = v.get('themoviedb_id')
    vals = []
    if isinstance(ids, dict): vals = [x for x in ids.values() if x]
    elif ids is not None: vals = [ids]
    for x in vals:
        try: n = int(x)
        except Exception: continue
        if t == 'MOVIE': mov.add(n)
        else: tv.add(n); altro += 0
print(f"anime-list: {len(mov):,} id di FILM anime, {len(tv):,} id di serie/OVA/ONA")
print(f"id presenti in ENTRAMBE le liste: {len(mov & tv):,}")

film_con_flag = np.flatnonzero(ANIME & ~is_tv)
serie_con_flag = np.flatnonzero(ANIME & is_tv)
print(f"\nnel canone: {len(film_con_flag):,} FILM marcati ANIME, {len(serie_con_flag):,} serie marcate ANIME")
vero = [r for r in film_con_flag if int(K.metadati()['TIT'] is not None) and int(keys[r].split(':')[1]) in mov]
falso = [r for r in film_con_flag if int(keys[r].split(':')[1]) not in mov]
print(f"  film ANIME il cui id sta nella lista FILM anime (veri positivi): {len(vero):,}")
print(f"  film ANIME il cui id NON sta fra i film anime: {len(falso):,}")
collisione = [r for r in falso if int(keys[r].split(':')[1]) in tv]
print(f"  di cui id che collidono con una SERIE anime: {len(collisione):,}")
print("\n  esempi di FALSI POSITIVI (film marcati anime che non sono anime):")
for r in collisione[:12]:
    print(f"     {keys[r]:14s} {TIT[r][:40]:42s} {int(ANNO[r]) if ANNO[r] else ''}")

print("\n=== la riga 'Animazione d'autore' di oggi:")
for k in ['movie:337703','movie:32085','movie:9081','movie:24238','movie:586742','movie:2011','movie:838240','movie:682012']:
    r = row_of.get(k)
    if r is None: continue
    print(f"   {TIT[r][:36]:38s} ANIME={bool(ANIME[r])}  id={keys[r]}")
