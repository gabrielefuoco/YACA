Status: open
Type: task
Blocked by: 03

# 07 — Naming binomiale con astensione (sostituisce `TASSONOMIA_MIN_MEMBRI = 3`)

## Perché

La regola attuale (`services/graph/tassonomia.py`, `assegna_etichetta_cluster`) è una **copertura
maggioritaria**: quanti membri hanno almeno una keyword della voce, diviso il numero di membri, deve superare
`min_confidence` (0,50). Tratta uguale una keyword rarissima (`giallo italiano`, df 0,1%) e una generica
(`murder`, df 15%), e **su 2 membri una keyword di un solo titolo fa il 50%**.

Il rimedio applicato il 09/12 è stato una soglia di dimensione (`TASSONOMIA_MIN_MEMBRI = 3`): toglie i falsi
positivi ma **costa anche i nomi giusti** — sul profilo reale `{Flow, Il robot selvaggio}` (coesione 0,514,
animazione per famiglie) resta senza etichetta.

Il senior propone un test statistico che risolve **entrambi** i lati: rifiuta `{Robin Hood, Alex Cross}`
(«Docufiction true crime» con 1 membro su 2) e **accetta** `{Flow, Il robot selvaggio}` su 2 membri.

## Cosa deve uscire

1. **Prior per voce e per medium**, precalcolato una volta sul canone (~20 ms allo startup):
   `p_e = P(titolo casuale del medium soddisfa le keyword della voce e)` con smoothing di Laplace.
2. **Test binomiale esatto** con correzione di Bonferroni sulle 36 voci (`α_corr = 0,05/36 ≈ 0,0014`):
   `p_val = P(Bin(m, p_e) ≥ k)`. Rifiuta se `p_val > α_corr`.
   In più: **con `m = 2` si richiede `k = 2`** (un solo membro su due non è mai un pattern di gruppo).
3. **Punteggio IDF-pesato** fra le voci che passano, con **margine** (`score_1/score_2 ≥ 1,20`, altrimenti
   astensione) e **confidenza calibrata** `1 − min(1, p_val·36)`; si emette l'etichetta solo con
   `conf ≥ 0,80` (la soglia di teoria delle decisioni: costo di un'etichetta ridicola ≈ 4× il guadagno di una
   giusta).
4. **`TASSONOMIA_MIN_MEMBRI` scende a 2** — il lavoro lo fa il test — e il parametro **resta**, con la nota che
   è la guardia di sanità, non il criterio.
5. L'**LLM locale è bocciato a runtime** (impossibile in 512 MB e < 1 s): l'unico uso ammesso è offline, una
   tantum, per ripulire le keyword rumorose dentro `TASSONOMIA_36`.

## Cosa NON deve uscire

- **Il naming non deve guidare la topologia**: `unnameable rule` è già stata rimossa dal ticket 03 e non deve
  tornare in nessuna forma (un interesse reale senza etichetta si serve col fallback, non si spezza).
- Non cambiare le 36 voci in questo ticket (la curatela è del proprietario); al massimo si segnalano le voci
  con keyword troppo generiche.
- Non toccare `format_phv()`: il fallback «Perché hai visto X e Y» resta la rete di sicurezza.

## Come si verifica

1. **Casi di controllo** (devono essere unit test):
   - `{Robin Hood, Alex Cross}` con `k=1, m=2` → **astensione** (oggi produrrebbe «Docufiction true crime»);
   - `{Flow, Il robot selvaggio}` con `k=2, m=2` e `p_e ≈ 0,02` → **«Animazione per famiglie» accettata**
     (oggi, con `MIN_MEMBRI = 3`, non riceve nome);
   - un cluster con due voci quasi pari → **astensione** per margine.
2. **Falsi positivi < 5%** su un campione manuale di 50 cluster del banco Trakt (etichetta giudicata a mano
   leggendo i membri) — il numero va incollato nel ticket.
3. **Tasso di astensione** riportato: se sale sopra il 60% il criterio è troppo severo, e si rivede `α_corr`.
4. `py -m pytest services/graph/tests -q` — `test_nessun_nome_tassonomico_sotto_tre_membri` va **riscritto**:
   la regola nuova non è «≥ 3 membri» ma «significatività statistica + margine».

---

## Riferimento Senior

§E.16 (i due meccanismi, la formula del p-value, il codice di `precalcola_prior_tassonomia` e
`nomina_cluster_calibrato`), §E.17 (la soglia `p* = C/(C+1) = 0,80` e perché il nome generico è sempre meglio
di quello specifico sbagliato), §5.3 dell'handoff (il difetto della maggioranza su 2 membri).
