"""Tre corse: A produzione, B patchato mono-medium, C patchato con semi MISTI (cross-medium)."""
import json, sys, time
sys.path.insert(0, '/app/services')
from graph import parametri as P
from graph import servizio as S

mono = json.load(open('/tmp/payloads.json', encoding='utf-8'))
mix = json.load(open('/tmp/payloads_mix.json', encoding='utf-8'))

def corsa(payloads, mode):
    if mode == 'A':
        P.RARITA_GAMMA = 0.0; P.RARITA_QUALITA_DELTA = 0.0
        P.DIVERSITA_SAGA_MAX = 0; P.DIVERSITA_REGISTRA_MAX = 0
        P.DIVERSITA_REGISTA_MAX = 0; P.PROFILO_PESO = 0.0; P.RESIDUI_MAX_RIGHE = 0
    elif mode == 'B':
        P.RARITA_GAMMA = 0.75; P.RARITA_QUALITA_DELTA = 1.0
        P.DIVERSITA_SAGA_MAX = 1; P.DIVERSITA_REGISTA_MAX = 2
        P.PROFILO_PESO = 0.30; P.RESIDUI_MAX_RIGHE = 6
    else:
        P.RARITA_GAMMA = 0.75; P.RARITA_QUALITA_DELTA = 1.0
        P.DIVERSITA_SAGA_MAX = 1; P.DIVERSITA_REGISTA_MAX = 2
        P.PROFILO_PESO = 0.30; P.RESIDUI_MAX_RIGHE = 6
    out = {}
    for modo, pl in payloads.items():
        t0 = time.perf_counter()
        status, res = S.esegui_scaffali(pl)
        out[modo] = {'status': status, 'secondi': round(time.perf_counter()-t0, 3), 'res': res}
    return out

print('A: patch con leve nuove SPENTE (gamma 0, cap 0, profilo 0, residui 0) — isola l effetto del solo PESO_TIPO')
print('B: patch (mono-medium)')
print('C: patch + semi misti (cross-medium)', flush=True)
A = corsa(mono, 'A'); B = corsa(mono, 'B'); C = corsa(mix, 'C')
json.dump({'A': A, 'B': B, 'C': C}, open('/out/tre.json', 'w', encoding='utf-8'))
for et, d in (('A', A), ('B', B), ('C', C)):
    for modo, x in d.items():
        st = x['res'].get('statistiche', {})
        print(f"{et} {modo:9s} righe={st.get('righe')} coperti={st.get('semi_coperti')}/{st.get('semi_totali')} {x['secondi']:.2f}s")
