Status: open
Type: task

# 52 — Sinonimi delle keyword SOLO per i semi orfani (loved/liked/watched), righe e gate invariati

## Perché

Il ticket 51 (sinonimi del grafo gerarchico) è fallito **perché l'espansione toccava la
generazione** (temi/veti di coppia, proiezione sui concetti → righe fuse, −78) **e il gate** (V2 →
4.350 FALSE, rumore 50%). Ma l'idea del proprietario resta: **un segnale forte non deve restare
nascosto**. Sull'attuale `dump-g13b` restano **29 semi su 60 fuori** sul profilo vero
(`REOZrGNRr3`), fra cui `loved` (Robin Hood 12 play, House of the Dragon, NieR:Automata, Witch
Hat Atelier), `liked` (Oppenheimer, Avatar - La leggenda di Aang) e `watched` con molti replay
(Friends 20, New Girl 17, Hunter x Hunter 4, The Bear 3).

**Variante proposta**: usare i sinonimi **solo per i semi orfani** — cioè per decidere se un seme
orfano appartiene a una riga esistente o a un concetto (Stadio A/B/C) — **senza** cambiare le
righe servite, i nomi e il gate (che restano esatti come in g13b).

## Cosa fare

1. **Ambito ristretto** (un punto solo, dietro un flag nuovo o riusando `KW_SINONIMI_ATTIVO` con
   un ambito separato — dichiaralo): l'espansione `espandi_sinonimi(kws)` (già in
   `tassonomia.py`, ticket 51) si applica **soltanto**:
   - **Stadio A**: il verdetto del seme orfano verso la riga ospite (`_verd_struttura_nome` /
     `valuta_titolo`), così un orfano che porta un **sinonimo** della keyword della firma vale
     `verd == 1`; il resto della regola (`regola_stadio_a`: struttura compatibile, legame nel
     grafo, ≥4 vicini per il ramo «tag mancante») resta com'è;
   - **Stadio B**: il `tema_riga` del seme orfano (matching orfano→concetto per il bridge);
   - **Stadio C**: il matching del singolo `loved`/`liked` sul concetto col doppio sigillo.
   **NON** si applica a: `clusters()` (tema/veto di coppia), `_kw_pre`/proiezione dei concetti,
   generazione dei blueprint, `prova_del_nome`/`conferme_del_nome` (gate esatto), nomi e famiglie.
2. **Il seme orfano assorbito come `semi_membri`** non cambia i titoli serviti; se è forte
   (`loved`/`liked` o `plays ≥ ORFANI_STADIO_A_PLAYS_MIN`) e fa restart, vale la guardia di
   sempre (0 FALSE / 0 UNKNOWN nei primi 5).
3. **Bug preesistente da chiudere** (trovato dal ticket 51, esposto dalla V1): `sh.anime` può
   restare stantio dopo una fusione + `_filtra_riga_12` (`P32 series «Anime · Mondo fantastico»`
   con `anime=False` nel dump e 33 titoli che il gate esatto rifiuterebbe). Ricalcola `anime` dopo
   il filtro (o vieta il prefisso «Anime ·» quando `ammetti_animazione` è False) + test dedicato.
4. **Misure** (env di sempre):
```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```
   `misura.py --tag orf51` (flag acceso) e `misura.py --tag orf51off` (flag spento = deve dare
   **dump identico a `dump-g13b.json`**), `audit.py`, `gate_g13.py`, `gate_g42.py`, `gate_g43.py`,
   `reale_vero.py --json reale-orf51.json`, `_diag_g13b.py` sul profilo vero.

## Accettazione

- Flag spento = dump **identico** a `dump-g13b.json` (591 righe).
- Flag acceso: righe **≥ 591**, Purity@12 **100%**, **0** violazioni indipendenti, **0** FALSE su
  tutta `sh.titoli`, 0 nomi vietati / famiglie / duplicati, G42 28/29, G43 0 broad nudi,
  determinismo ok, latenza ≤1.300 ms, suite verde (+1 rosso preesistente).
- **Righe servite**: identiche a g13b salvo le righe **nate** dallo Stadio B/C (elencale) o
  cambiate da un restart (spiegale). Se una riga buona del giro 13 sparisce o peggiora, dillo.
- **Copertura semi** in salita: banco **> 41,2%**; profilo vero **> 31/60**. Elenca quali dei 29
  semi fuori entrano (Figli dell'IA, sitcom, HotD/Knight/Robin Hood/Spartacus, NieR, Witch Hat
  Atelier, Oppenheimer, Avatar Aang…) e con quale sinonimo/riga.
- Se il saldo è nullo o peggiora, **dillo con i numeri** e lascia il flag spento.

## File

`services/graph/interessi.py`, `services/graph/tassonomia.py`, `services/graph/parametri.py`,
`services/graph/tests/test_tema_prima_giro15.py`, `.scratch/tema-prima/` per le misure.
