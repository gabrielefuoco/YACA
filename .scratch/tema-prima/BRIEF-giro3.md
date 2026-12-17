# Brief — giro 3: dal nome-a-posteriori al nome-contratto

## Goal (una frase)

Chiudere i ticket **14-20**: il nome di una riga smette di essere un audit a posteriori su una lista
nata dalla co-visione e diventa il **contratto** che definisce cosa la riga può contenere — e ogni
numero che riporti deve venire dall'audit del ticket 20, non dalle strutture interne.

## La fonte del disegno

`C:/Users/gabri/AppData/Local/Temp/yaca-handoff/rips.txt` (894 righe): la consulenza di un senior
esterno che ha visto il codice e i dati ma non il repo. Leggila **tutta** prima di scrivere codice:
contiene l'architettura (`concept-first` + PPR vincolata + set cover), la formalizzazione del naming
(`Prec^1.5 · Spec_norm · Cov^0.5 · Coer`), il predicato ternario TRUE/UNKNOWN/FALSE, il lift di
coerenza, la letteratura e **codice Python pronto** per le tre parti difficili (§4.1-4.3).
Non è vangelo: i punti in cui ci discostiamo sono elencati sotto, e i ticket hanno la precedenza.

## Dove sta il lavoro

Repo `C:/Users/gabri/APP/YACA` (Windows, `bash`, **`py -3`**). Il working tree **non è committato**:
due giri di lavoro sono già dentro (`git status` per vederli). Costruisci sopra, non annullare niente.

Leggi, in ordine: `map.md`, i ticket `07-13` (status resolved: cosa è già stato fatto), il report del
giro 2 (`~/.herdr/slaves/reports/b724c98b-*.md`) e le due review
(`c2b1b17f-*.md` = numeri, `b42353c9-*.md` = codice, con i due bloccanti), poi i ticket nuovi
**14-20** e infine `rips.txt`.

## Env giuste (le `YACA_*` sono no-op: è già costato un bug)

```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```

Strumenti pronti (estendili, non riscriverli): `.scratch/tema-prima/{misura,run_misura,reale_vero,genera_dossier}.py`,
i dump `dump-prima.json` / `dump-dopo.json` / `dump-t07c.json`, `.scratch/payload_reale.json` (profilo
vero: 21 film + 41 serie), `.scratch/profili_sintetici/` (40 profili × 180 semi),
`.scratch/valutazione_sintetica/{prima,dopo,dopo2}/` (dossier).

## Ordine (con i gate)

```
20 (audit)  ← PRIMA DI TUTTO: senza il metro, ogni numero è un'opinione
14 → 15 → 16 → 17      (blocco 1: fix mirati, un'ora ciascuno)
    └─ GATE A: banco + profilo vero, tabella prima/dopo, suite verde
18 (ontologia + estensione + lift + studi)   [artefatto offline]
    └─ GATE B: hold-out Precision@3 ≥ 0.70; se non passa, la propagazione NON entra
19 (PPR vincolata + candidati per concetto + set cover)
    └─ GATE C: HeadPrecision sul testo del nome ≥ 90% a ≥3/5; banco senza regressioni
```

**Se il tempo o la complessità esplodono**: fermati a un gate e scrivi il report con lo stato reale.
Non consegnare il 19 a metà: o il retrieval vincolato è completo e misurato, o non si tocca.

## Baseline da battere (tutto con la config di produzione)

| metrica | valore attuale |
|---|---|
| righe servite (40 profili) | 720 (18,0 per profilo) |
| righe di cluster con un nome | 100% |
| HeadPrecision del nome ≥3/5 (unione keyword) | 91,3% — con **la keyword che dà il nome**: **79,0%** |
| righe-saga con <6 titoli della collezione | **34 su 40** |
| righe con nome <3/5 | 51 su 510 (10%) |
| `semi_membri` incoerente | 80 su 720 (11%) |
| mini-righe | 172 su 720 (24%) |
| giudizio in cieco | 29,3% BUONE / 42,1% VAGHE / 28,6% SBAGLIATE |
| tempo per chiamata | 1,97 s |
| profilo vero | 18 righe: 12 nominate (9 serie + 3 film) + 6 mini |

## Punti in cui ci discostiamo dal senior (i ticket vincono)

1. **`used_concepts`** deve essere scopato **per medium**: *Dark fantasy* film e *Dark fantasy* serie
   sono due righe legittime.
2. **Riusa `rbo_top`** (già testato) invece del `rbo_prefix` del suo codice, che è un'approssimazione.
3. **Il salvataggio dei gruppi scollegati dal grafo** (`idf ≥ 5.5 e lift ≥ 5`) è ammesso **solo** se
   poi la PPR vincolata produce una testa che conferma il concetto: il candidato deve poter morire.
4. **La propagazione entra solo se passa l'hold-out** (Gate B). Non è un dettaglio: è la differenza fra
   un artefatto verificato e un artefatto che inventa.
5. **Non toccare** il grafo `W`, la PPR (`engine.raccomanda_multi`), `U(r)`, il determinismo, le
   dipendenze. Nessun LLM, nessun servizio esterno, CPU.

## Regole di lavoro

- **Ogni numero con il comando accanto.** Il giro 1 è stato bocciato per tre numeri non riproducibili
  (38,6% invece di 82,2%; «0 nomi diversi» invece di 2; «61 voci» invece di 58): non ripetere.
- **Nessun test adeguato all'esito.** Se un'invariante cade, si scrive il numero vero e si dichiara.
- **Nessun commit, nessun push, nessun deploy, nessun SSH.** La tornata in cieco la lancia il master.
- Test: `py -3 -m pytest -q` → oggi **220 verdi / 2 rossi preesistenti**
  (`tests/test_graph_pipeline.py::test_i_metadati_riproducono_i_numeri_noti` — drift COZY
  36309 vs 36396 — e
  `services/graph/tests/test_interessi.py::test_premerge_saghe_senza_coesione_unisce_capitoli_separati`),
  5 saltati. Non toccare i due rossi; non cancellare test senza elencarli.
- Determinismo: due run con `PYTHONHASHSEED` diversi → dump identico.

## Cosa riportare

1. **Per ogni ticket**: cosa hai cambiato (file + funzioni), numero prima/dopo contro l'accettazione,
   raggiunta o no. Se non raggiunta, **il numero vero** e cosa hai provato.
2. **I gate A/B/C** con i numeri (e se un gate è fallito, cosa resta spento di conseguenza).
3. **Il profilo vero riga per riga**: nome, concetto, primi 6 titoli, `HeadPrecision` per parte.
4. **Le 12 righe buone storiche**: c'è ancora / sostituita da X / sparita e perché.
5. **Test**: verdi/rossi/saltati e l'elenco esatto di aggiunti, riscritti, rimossi.
6. **`git diff --stat`** e i file nuovi (artefatti compresi: percorso, dimensione, sha256).
7. **I rischi aperti** in ordine di quanto ti preoccupano, e cosa non ha funzionato come il senior
   prevedeva.
