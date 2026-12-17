# Brief — tema-prima: 6 ticket, il tema prima del nome

## Goal (una frase)

Eseguire i sei ticket di `.scratch/tema-prima/issues/` in ordine, così che le righe di YACA nascano da un
**tema condiviso dai semi** invece che da un nome cercato dopo, misurando ogni passo sul banco dei 40
profili sintetici già pronto.

## Dove sta il lavoro

Repo: `C:/Users/gabri/APP/YACA` (Windows, shell `bash`; il Python è **`py -3`**, mai `python`).

Leggi, in quest'ordine, prima di scrivere una riga:

1. `.scratch/tema-prima/map.md` — la diagnosi misurata (casi A/B/D) e la destination.
2. I sei ticket: `.scratch/tema-prima/issues/01-*.md` … `06-*.md`. Ognuno ha Cosa fare, Accettazione, File.
3. `services/graph/interessi.py` — `scaffali()` (≈3043), `clusters()` (≈2319),
   `_prova_catalogo_moltiplicatore()` (≈2242), `_build_cluster_evidence()` (≈2157).
4. `services/graph/tassonomia.py` — `assegna_etichetta_cluster()` (≈1176), `nomina_cluster_calibrato()`
   (≈749), `nomina_da_keyword_stabile()` (in `etichette_kw.py`).
5. `services/graph/etichette_kw.py` (la mappa, 61 voci) e `services/graph/parametri.py`.
6. Gli script di misura già esistenti, che riuserai: `.scratch/genera_dossier_sintetici.py`,
   `.scratch/statistiche_profili.py`, `.scratch/diagnosi_tema.py`, `.scratch/diagnosi_tema_d.py`,
   `.scratch/analisi_fallback.py`, `.scratch/verdetti_sintetici.json`.

## Stato di partenza (non romperlo)

- Il working tree ha modifiche **non committate e volute**: `services/graph/{interessi,parametri,
  tassonomia,etichette_kw}.py` + `services/graph/tests/test_interessi.py` (saga→"Altri come X", `firma`
  su Horror soprannaturale, `_composto`, `CLUSTERING_PROVA_PONTE=False`, rimozione della fusione per
  parola dominante). **Non le annullare, non le riformattare**: costruisci sopra.
- `CLUSTERING_PROVA_PONTE=False` è il default attuale. Il ticket 02 lo sostituisce (o lo assorbe): decidi
  tu e **scrivi in Esito** quale dei due resta.
- Test: `py -3 -m pytest services/graph -q` (c'è `pytest.ini` con `pythonpath = services`).
  Base: **205 verdi, 2 rossi preesistenti** — `test_i_metadati_riproducono_i_numeri_noti` (drift COZY
  36309 vs 36396) e `test_premerge_saghe_senza_coesione_unisce_capitoli_separati`. Non sono tuoi: non
  ripararli, ma non aggiungerne altri.
- Determinismo: due run devono produrre lo stesso dump byte-identico. Niente `random`, niente `hash()`;
  dove serve varietà si usa CRC32 (vedi `_variante_fallback`).

## Il banco di misura (usalo a ogni passo, non solo alla fine)

I 40 profili sintetici sono pronti: `.scratch/profili_sintetici/profilo_NN_*.json`
(10 congrui, 10 misti, 20 random, 180 semi ciascuno) e i dossier ciechi in `.scratch/valutazione_sintetica/`.
Sono la cronologia che l'utente vuole rivedere alla fine: **i risultati per ticket vanno misurati su
questi**, non solo sul profilo reale.

Per girare con la config di produzione (transizione `pota100-lineare`, la stessa del server):

```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
py -3 .scratch/statistiche_profili.py        # righe, mini, fallback, incrocio fonte×taglia
py -3 .scratch/diagnosi_tema.py              # casi A/B/C/D
py -3 .scratch/diagnosi_tema_d.py            # quali temi restano senza etichetta
```

Senza quelle env la transizione è `pota16` e i numeri non sono confrontabili con la produzione: **dillo
nel report se in qualche misura le hai dimenticate**.

Baseline da battere (40 profili, 923-939 righe, giudizio umano in cieco dei 5 slave precedenti):

| metrica | base |
|---|---|
| BUONE / VAGHE / SBAGLIATE | 16,4% / 57,4% / 26,2% |
| righe con nome (non "Perché hai visto X") | 44% |
| righe per profilo | 23,5 |
| caso A (nessun tema) | 126 righe su 424 senza nome (30%) |
| caso D (tema perso dal naming) | 166 righe (39%) |
| temi in mappa | 28% |

Il profilo reale dell'utente è **REOZrGNRr3**; il payload che l'app manda sta in `/tmp/payload_reale.json`
sul server mate (41 semi serie, 21 film). Se ti serve in locale, chiedilo con `slaves ask` invece di
inventarlo: le righe attuali buone da non perdere sono *Anime shōnen*, *Isekai · Magia*, *Dark fantasy*,
*Fantascienza post-apocalittica*, *Magia*, *Animazione d'autore*, *Animazione 3D*, *Neo-noir*,
*Medical drama*, *Supereroi*, *Sitcom*, *Altri come Avatar*.

## Ordine e regole di lavoro

1. **01** (mappa a copertura piena) è indipendente: fallo per primo, da solo, con lo script di controllo
   `01-copertura.py` che il ticket chiede di scrivere.
2. **02** è la mossa che tocca il prodotto: prima il **sweep** su `CLUSTERING_TEMA_IDF_MIN ∈ {4,5,6}` e
   `PROVA_TEMA` on/off su REOZrGNRr3 **e** sui 40, poi il default. Se una soglia svuota il profilo reale,
   fermati e chiedi (`slaves ask`) invece di scegliere tu.
3. **03**, **04**, **05** nell'ordine: ognuno ha la sua accettazione, e va misurata prima di passare al
   successivo. Se un ticket non raggiunge la sua accettazione, **non lo forzare**: scrivi nel report il
   numero vero e cosa hai provato.
4. **06** è il banco finale: rifai il baseline con `pota100-lineare`, rigenera i dossier
   (`.scratch/genera_dossier_sintetici.py`), e **fermati lì**: la tornata di slave in cieco la lancio io.
   Lasciami: dossier pronti, tabella prima/dopo con le metriche del ticket 06, e il comando esatto che hai
   usato.
5. **Non committare e non deployare.** Decido io dopo la code review e dopo la tornata di valutazione.
   Niente `git push`, niente Docker, niente SSH sul mate.

## Il comando che verifica il lavoro

```bash
py -3 -m pytest services/graph -q                     # 205 verdi + 2 rossi preesistenti, invariati
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
py -3 .scratch/statistiche_profili.py                 # righe, nominate, temi
py -3 .scratch/diagnosi_tema.py                       # casi A/B/C/D: A→≤5%, D→≤5%
py -3 -c "import sys; sys.path.insert(0,'services')" && echo imports-ok
```

Il tempo di una passata sui 40 profili è ~4 minuti: mettilo in conto, non abbreviare il numero di profili.

## Cosa riportare (report file del protocollo + `done --body`)

1. **Per ogni ticket**: cosa hai cambiato (file + funzioni), il numero prima/dopo contro la sua
   accettazione, e se l'hai raggiunta o no.
2. **La tabella finale**: BUONE/VAGHE/SBAGLIATE (non puoi giudicare tu: riporta solo le metriche
   oggettive — % righe con nome, casi A/B/D, temi in mappa, righe per profilo, tempi) e il comando per
   rifare i dossier.
3. **Test**: quanti verdi/rossi, e l'elenco esatto dei test che hai aggiunto, riscritto o rimosso.
4. **I rischi aperti**: dove la soglia è fragile, quali voci della mappa sono discutibili, cosa
   probabilmente non reggerà alla tornata in cieco.
5. **Un elenco di `git diff --stat`** e i file non tracciati che hai creato.

Se un ticket richiede una decisione di prodotto (quante righe servire, quali nomi tenere), usa
`slaves ask --run <runId> --question "…" --options "…"` e fermati ad aspettare.

---

**Correzione (ticket 11, D10):** `ASSI_CANONE_PATH` e `KW_TFIDF_DIR` — non le `YACA_ASSI_CANONE_PATH` / `YACA_KW_TFIDF_DIR` che stavano qui sopra. Il codice legge le prime due: le `YACA_*` erano no-op silenziosi, e chi cambiava artefatti alternativi credeva di averlo fatto.
