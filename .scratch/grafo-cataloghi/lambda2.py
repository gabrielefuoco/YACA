import json, os, sys
import numpy as np
sys.path.insert(0, '/app/services')
from graph import canon as K, parametri as P
import graph.servizio as SV
from graph.runtime.engine import Engine

payloads = json.load(open('/tmp/payloads.json', encoding='utf-8'))
eng = Engine.carica_transizione(os.environ['YACA_TRANSIZIONE_PATH'])
keys, row_of, N, is_tv = K.titoli(); TIT = K.metadati()['TIT']
out = {}
for lam in (0.0, 0.10, 0.15, 0.30):
    P.PROFILO_PESO = lam; P.RARITA_GAMMA = 0.75; P.RARITA_QUALITA_DELTA = 1.0
    P.DIVERSITA_SAGA_MAX = 1; P.DIVERSITA_REGISTRA_MAX = 2; P.RESIDUI_MAX_RIGHE = 6
    st, res = SV.esegui_scaffali(payloads['film'])
    out[str(lam)] = {s['catalog_id']: [t['key'] for t in s['titoli']] for s in res['scaffali']}
json.dump(out, open('/out/lambda.json', 'w'))
base = set(out['0.0'].get('yaca_12477_movie', []))
for lam in ('0.1', '0.15', '0.3'):
    riga = out[lam].get('yaca_12477_movie', [])
    nuovi = [k for k in riga if k not in base]
    print(f"lambda {lam}: riga Animazione d'autore ha {len(nuovi)} titoli nuovi su {len(riga)}")
    print('   ', ' · '.join(TIT[row_of[k]][:26] for k in nuovi[:10]))
