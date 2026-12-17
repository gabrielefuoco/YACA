Status: resolved (giro 1, run 384dc0e5)
Type: task
Blocked-by: 03, 04

# 05 — La riga esce solo se la testa conferma il nome; `firma` sulle voci di formato

Due difetti che producono i nomi falsi (26% delle righe):

1. **la verifica è lasca**: il nome si controlla su 8 titoli e ne basta la metà; con la testa
   ri-ordinata dal ticket 03 si verifica sui **primi 5**, e ne servono **3** (≥ 60%). Se il tema non è
   in 3 dei primi 5 titoli, la riga **non viene servita** (i semi tornano nel pool per le mini-righe
   solo se `loved`/`liked`). Il fallback "Perché hai visto X" per cluster sopravvive solo a
   `MINIRIGHE_FLOOR_RIGHE` righe servite, poi si spegne.
2. **le voci di tassonomia che affermano un formato/ambito non hanno `firma`**: `sitcom` basta per
   «Sitcom animate» su *The Office*, `boxing` per «Documentari sportivi» su *Rocky II*, `surrealism`
   per «Animazione d'autore» su *The Tree of Life*. Estendere `firma` a tutte le voci di formato/ambito:
   animate, documentari, musical, wrestling, cucina, motori, western, samurai, true crime, medical,
   giallo classico, fede, sit-com, antologia, cortometraggi.

## Cosa fare

- `RIGA_TESTA_N = 5`, `RIGA_TESTA_MIN = 3` in `parametri.py`; la guardia in `scaffali()` subito dopo
  il riordino del ticket 03, prima della selezione greedy (così il budget `n` va solo alle righe vere).
- `firma` obbligatoria per le voci elencate: la voce non è candidato se nessun titolo della testa ha
  una keyword di `firma`. Un test per voce (tabella in `tassonomia.py`).
- Le mini-righe non cambiano (1 seme, nome onesto per costruzione).

## Accettazione

- Banco (40 profili): SBAGLIATE ≤ 8% (base 26,2%), righe per profilo ≥ 10, VAGHE ≤ 35%.
- REOZrGNRr3: ≥ 12 righe servite tra film e serie; nessuna delle righe buone attuali sparisce.
- I tre casi citati (*The Office* → Sitcom animate, *Rocky II* → Documentari sportivi, *The Tree of
  Life* → Animazione d'autore) hanno un test di non-regressione ciascuno.
- L'app riduce a 6 + 6 righe come oggi: verificare che le 12 servite siano le prime 12 per `U(r)`.

## File

`services/graph/interessi.py` (`scaffali`), `tassonomia.py` (`firma`), `parametri.py`.
