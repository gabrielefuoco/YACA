"""Chi uccide la riga 'Animazione d'autore': il clustering o il filtro anime?"""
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
keys, row_of, N, is_tv = K.titoli(); m = K.metadati(); TIT = m['TIT']; ANIME = m['ANIME']

pl = payloads['film']
semi = pl['semi']; righe = np.array([row_of[s['key']] for s in semi])
elig = I.clusters(eng, righe=righe, medium=None,
                  eta=[s.get('eta_giorni') for s in semi], plays=[float(s.get('plays',1)) for s in semi], W_aff=W)
print('CLUSTER AMMISSIBILI (senza filtro anime):')
for sh in elig:
    membri = [TIT[righe[i]][:26] for i in sh.seeds_indices]
    print(f"   [{sh.nome_fonte:14s}] {sh.nome[:34]:36s} size={sh.size} anime={sh.anime} coesione={sh.consistenza:.2f}")

print('\nCON filtro anime=exclude (servizio, quello che vede l utente):')
st, res = esegui_scaffali(pl)
print(f"   righe servite: {len(res['scaffali'])}")
for sh in res['scaffali']:
    print(f"      {sh['nome_display'][:44]:46s} titoli={len(sh['titoli'])}")

print('\nE la riga che manca, quali titoli produrrebbe? (anime=e nessun filtro)')
pl2 = dict(pl); pl2['opzioni'] = {}
st2, res2 = esegui_scaffali(pl2)
for sh in res2['scaffali']:
    if "Animazione d'autore" in sh['nome_display']:
        print(f"   {sh['nome_display']}: {len(sh['titoli'])} titoli")
        for t in sh['titoli'][:10]:
            r = row_of[t['key']]
            print(f"      {TIT[r][:38]:40s} ANIME={bool(ANIME[r])}")
