Status: open
Type: task
Blocked by: 03

# 07 — Il nome viene da ciò che la riga ha davvero in comune

## Perché

Oggi il nome viene da 36 voci curate (`TASSONOMIA_36`) con una regola di **copertura maggioritaria** sulle
keyword (`≥ 50% dei membri`). Due difetti misurati sul profilo reale il 09/12/2026:

1. **il vocabolario è troppo stretto**: le righe che il grafo produce non stanno nelle 36 voci. `Nolan`,
   `bomba atomica`, `animazione 3D`, `Marvel` non ci sono. Risultato: 4 righe su 7 hanno come nome l'elenco
   dei semi («Perché hai visto Oppenheimer, Avatar: La via dell'acqua e Avatar: Fuoco e cenere»).
2. **quando una voce passa, può essere falsa**: `{House of the Dragon, Wonder Man}` si chiama «Sitcom
   animate» per via di `workplace comedy` su un membro su due (la soglia `TASSONOMIA_MIN_MEMBRI = 3` l'ha
   tamponata, ma è una pezza).

**La misura che apre la strada.** Per ogni riga servita ho contato le keyword condivise da ≥ 30% dei titoli:

| riga | keyword condivise | nome attuale |
|---|---|---|
| HotD / Wonder Man | `based on comic` 11/20 · `marvel cinematic universe` 9 · `superhero` 8 | «Sitcom animate» ❌ |
| Flow / Il robot | `3d animation` 15/20 | «Perché hai visto …» |
| Robin Hood / Alex Cross | `based on novel or book` 7 · `thriller` 7 | «Perché hai visto …» |
| Sitcom | `sitcom` 14 · `workplace comedy` 7 | «Sitcom» ✓ |
| HP / AHX / Léon | `based on novel or book` 7 | «Perché hai visto …» |
| Oppenheimer / Avatar | `sequel` 7 · `superhero` 6 | «Perché hai visto …» |

Il dato c'è, è già nel canone (`kw-tfidf`), e dice la verità. **Una riga mal nominata è nominabile in modo
vero senza aggiungere un solo dato.**

**La strada dei cataloghi curati è morta.** Misurato: la sovrapposizione fra le righe servite e i 253 preset va
dal **4% al 23%** (massimo: Marvel sulla riga Oppenheimer), e il match migliore è un falso positivo. Le righe
del grafo non sono i cataloghi curati: non si nominano con quelli.

## Cosa deve uscire

Una funzione di naming a **tre regole in ordine**, ognuna dichiarata, che si astiene quando non sa:

**Regola 1 — keyword condivise (nuova, prioritaria).**
Si prendono le keyword dei primi 20 titoli della riga. Si tengono quelle presenti in **almeno il 30%** dei
titoli (minimo 3). Si ordina per **copertura pesata per IDF** (una keyword rara dice più di `sequel`). Si
compone il nome da **1-2 keyword** tramite una **mappa di etichette in italiano** (nuovo modulo
`services/graph/etichette_kw.py`, dizionario curato e documentato, ~40-60 voci: `sitcom` → «Sitcom`,
`3d animation` → «Animazione 3D`, `marvel cinematic universe (mcu)` → «Marvel», `superhero` → «Supereroi»,
`based on comic` → «Dal fumetto», `based on novel or book` → «Tratto da un libro», `middle ages (476-1453)`
→ «Medioevo», `atomic bomb` → «Bomba atomica», `thriller` → «Thriller», …). Una keyword **senza etichetta non
si usa**: meglio tacere che scrivere `aftercreditsstinger`.
Si astiene se la copertura della migliore keyword è sotto il 30% (righe come «Animazione d'autore», che non ha
una keyword dominante ma un nome curato giusto).

**Regola 2 — la tassonomia curata (esistente, ma con test di significatività).**
Se la regola 1 si astiene, si prova `TASSONOMIA_36` con il test **binomiale** del Senior (§E.16): prior `p_e`
per voce e per medium precalcolato sul canone, `p_val = P(Bin(m, p_e) ≥ k)`, Bonferroni su 36 voci
(`α/36 ≈ 0,0014`), margine `score_1/score_2 ≥ 1,20`, confidenza `≥ 0,80`. Sostituisce
`TASSONOMIA_MIN_MEMBRI = 3` (che scende a 2: il lavoro lo fa il test) e **recupera i nomi giusti sui cluster
da 2 membri** — `{Flow, Il robot selvaggio}` deve tornare «Animazione d'acqua»/«Animazione per famiglie».

**Regola 3 — astensione.**
Nessuna delle due: fallback «Perché hai visto X e Y». **Sempre meglio un nome generico vero di uno specifico
sbagliato**: l'asimmetria dei costi è nel §E.17 del Senior (un'etichetta ridicola costa ~4× il guadagno di una
giusta).

## Cosa NON deve uscire

- **Non** usare i cataloghi curati (misurato: non somigliano alle righe).
- **Non** usare un LLM a runtime (512 MB, < 1 s).
- **Non** toccare la topologia: il naming non decide quali cluster esistono (`unnameable rule` è già stata
  rimossa dal ticket 03 e non torna).
- **Non** inventare etichette per keyword che non sono nella mappa: si astiene.
- Non cambiare le 36 voci curate: la curatela è del proprietario.

## Come si verifica

1. **Le 7 righe del profilo reale, nome attuale → nome nuovo**, con la riga di tabella che giustifica ognuno
   (le keyword condivise e la loro copertura). La prova che conta: la riga `{House of the Dragon, Wonder Man}`
   **non** deve più chiamarsi «Sitcom animate»; la riga `Flow / Il robot` deve avere un nome, non l'elenco.
2. **Falsi positivi < 5%** su un campione manuale di 20 righe del banco Trakt (etichetta giudicata leggendo i
   titoli): il numero va incollato nel ticket.
3. **Tasso di astensione** riportato: se sopra il 50% in modalità tassonomia, `α` è troppo severo.
4. `py -m pytest services/graph/tests -q` — i test esistenti sul naming vanno **riscritti** sul contratto
   nuovo (regola 1 → 2 → 3), non cancellati. Il test
   `test_nessun_nome_tassonomico_sotto_tre_membri` diventa `test_la_regola_1_vince_sulla_tassonomia` +
   `test_astensione_quando_nessuna_keyword_e_dominante`.

---

## Riferimento Senior

§E.16 (binomiale, prior sul canone, IDF, margine, codice di `precalcola_prior_tassonomia` e
`nomina_cluster_calibrato`), §E.17 (la soglia `p* = 0,80` e l'asimmetria dei costi). La regola 1 (keyword
condivise) **non** è del Senior: nasce dalla misura del 09/12 sul profilo reale, e la sua evidenza è la
tabella in cima.
