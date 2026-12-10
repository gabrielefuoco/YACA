"""PRIMA (gamma 0, delta 0, cap 0 = produzione, riprodotta esattamente) vs DOPO (0.75, 1.0, cap 1/2)."""
import json
import sys
import time

sys.path.insert(0, '/app/services')
from graph import parametri as P
from graph import servizio as S

payloads = json.load(open('/tmp/payloads.json', encoding='utf-8'))


def corsa(gamma, delta, saga, regista):
    P.RARITA_GAMMA = gamma
    P.RARITA_QUALITA_DELTA = delta
    P.DIVERSITA_SAGA_MAX = saga
    P.DIVERSITA_REGISTA_MAX = regista
    out = {}
    for modo, pl in payloads.items():
        t0 = time.perf_counter()
        status, res = S.esegui_scaffali(pl)
        out[modo] = {'status': status, 'secondi': round(time.perf_counter() - t0, 3), 'res': res}
    return out


prima = corsa(0.0, 0.0, 0, 0)
dopo = corsa(0.75, 1.0, 1, 2)
json.dump({'prima': prima, 'dopo': dopo}, open('/out/A3.json', 'w', encoding='utf-8'))
print('ok')
for etichetta, d in (('PRIMA', prima), ('DOPO', dopo)):
    for modo, x in d.items():
        st = x['res'].get('statistiche', {})
        print(f'{etichetta} {modo:9s} righe={st.get("righe")} semi={st.get("semi_coperti")}/{st.get("semi_totali")} {x["secondi"]:.2f}s')
