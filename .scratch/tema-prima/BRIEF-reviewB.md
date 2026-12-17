# Brief — code review B: il codice è corretto, deterministico, e non ha rotto altro?

## Goal (una frase)

Rivedere il diff dei 6 file modificati come farebbe un revisore severo: correttezza, determinismo,
contratti delle funzioni esistenti, prestazioni, codice morto — e dire che cosa si romperà in
produzione se questo diff viene deployato.

## Contesto

Lo slave `tema` (run `384dc0e5`) ha eseguito i 6 ticket di `.scratch/tema-prima/issues/` implementando
"il tema prima del nome". Report:
`C:/Users/gabri/.herdr/slaves/reports/384dc0e5-339a-4ebf-bef3-0a5dea471c88.md` (leggilo: §2 tabelle, §3
test, §4 rischi, §5 diffstat).

Repo: `C:/Users/gabri/APP/YACA` (Windows, `bash`, **`py -3`**). Il diff è **non committato**:

```
 services/graph/etichette_kw.py                | 400 +++++-
 services/graph/interessi.py                   | 409 +++++-
 services/graph/parametri.py                   |  33 ++
 services/graph/tassonomia.py                  | 237 +++-
 services/graph/tests/test_interessi.py        | 299 +++-
 services/graph/tests/test_rarita_diversita.py |  31 +-
```

Il codice **pre-ticket** è in `.scratch/tema-prima/prima/*.py` (4 file): usalo come termine di
confronto. Il tuo riferimento è leggere `git diff` e questi file, non solo il report.

## Cosa verificare (in ordine)

### Determinismo (bloccante)
1. Nessun `random`, nessun `hash()` di Python, nessun `set` iterato in un punto che decide un ordine,
   nessun `sorted` senza chiave totale. Cerca anche i `dict` che finiscono in un `for` che produce nomi.
2. Con le env di produzione, due run consecutive devono dare un dump **byte-identico**. Il modo più
   economico: `py -3 .scratch/tema-prima/misura.py --tag d1 --solo 6 profili` (se lo script supporta un
   sottoinsieme; altrimenti usa `.scratch/tema-prima/reale.py` o uno script tuo su 3 profili), due
   volte, e confronta il JSON con `sha256sum`. Riporta l'hash.

### Contratti rotte
3. **`CLUSTERING_PROVA_PONTE` è stato rimosso** dal codice e da `parametri.py`. Cerca **tutti** i
   riferimenti residui in repo (codice, test, `.scratch`, `docker-compose*.yml`, `docs/`): un env var
   che resta nel compose del server (`/srv/yaca/docker-compose.yml` ha molte `YACA_*`) non rompe nulla
   ma va dichiarato. Il parametro era referenziato da qualche test?
4. **`_prova_catalogo_moltiplicatore`** ora restituisce anche la matrice `con_tema`: è cambiata la firma.
   Cerca **tutti** i chiamanti (anche in `.scratch/*.py`, che sono script di misura: se uno si rompe,
   dillo). Idem per `_build_cluster_evidence` (nuovo campo), `Shelf` (nuovo campo `tema`),
   `FONTI_NOMINATE` (ora include `"tema"`): chi ramifica su `nome_fonte`/`FONTI_NOMINATE`?
   (`_label_dedup`, `unisci_cluster_tassonomia_identici`, l'app in `src/`, il frontend: cerca
   `nome_fonte` in tutto il repo).
5. **`RIGA_TESTA_N=5` / `RIGA_TESTA_MIN=3`**: la guardia è **prima** della selezione greedy. Se
   scarta righe, il budget `n` può non essere riempito: verifica che con un profilo reale `n=16` per
   medium non si scenda sotto le 12 righe servite totali (l'app ne mostra 6+6). Cerca anche il caso
   limite: profilo con **1 solo seme** (test esistente `test_singolo_seme`?), e profilo con tutti i
   semi `library` (nessuna mini-riga ammessa): quante righe escono? Se zero, è una regressione visibile.
6. **`nomina_da_keyword_stabile`** non è più chiamata da `assegna_etichetta_cluster` ma è ancora
   testata e usata da `nomina_cluster_calibrato`: è codice morto o ancora vivo? Se morto, quanto codice
   e quanti parametri (`NAMING_KW_*`) restano appesi? Elencali — non cancellarli, ma dillo.
7. **`etichette_troppo_vicine`**: guardia nuova non richiesta dal ticket. È deterministica? Ha casi in
   cui blocca un composto **giusto** (es. «Anime · Isekai»)?

### Le due ottimizzazioni dichiarate in §4.9 (vanno verificate, non credute)
8. **(a)** `X[:, colonne_rare]` → maschera sugli indici: il risultato è **bit-identico** a prima? Scrivi
   un test che confronti i due modi di calcolare la stessa maschera su 200 righe reali.
9. **(b)** la camminata delle mini-righe troncata a `quota + 5`: cambia **quali** mini-righe escono?
   Se il pool era ordinato e si servono le prime `quota`, il troncamento deve essere invisibile.
   Verificalo confrontando, su 5 profili, l'elenco delle mini-righe servite con e senza troncamento
   (puoi forzare `quota+5` grande con un monkeypatch nello script). Se cambia l'ordine o il contenuto,
   è una regressione silenziosa.

### Qualità del codice
10. Il diff è leggibile? Funzioni nuove (`_matrice_keyword_condivise`, `_tema_dai_membri`,
    `_maschera_keyword_rare`, `_idf_keywords`, `_tema_con_gruppo`, `_riordina_per_tema`): nomi onesti,
    docstring che dicono **perché**, nessun parametro magico non dichiarato in `parametri.py`.
11. `staple_diet_split`, `_cluster_ammesso`, `premerge_saghe_senza_coesione`: sono state toccate? Se
    sì, il comportamento è lo stesso?
12. Le 372 voci di `etichette_kw.py`: c'è un test che ne verifica i vincoli (≤32 caratteri, no `&`,
    etichette uniche)? Il report dice che il test è stato **riscritto** da "40-60 voci" a "300-450": una
    soglia numerica al posto di un invariante è debole — dillo e proponi l'invariante giusto.
13. `docs/CHANGELOG.md`, `docs/AI_ENGINE.md`, `docs/ALGORITHMS.md`: il cambiamento (tre fonti → tema
    primo, `PROVA_PONTE` ritirato) rende **falsa** qualche frase di questi documenti? Elenca
    file:riga da aggiornare (non aggiornarli tu).

## Regole

- **Non modificare il codice di produzione.** Bug: file:riga + correzione proposta. Script tuoi in
  `.scratch/tema-prima/reviewB/`.
- Niente `git commit`, niente deploy, niente SSH.
- Ogni affermazione con il comando che l'ha prodotta.

## Cosa riportare

Un elenco di finding con: **gravità** (bloccante / da correggere / cosmetico), file:riga, cosa è
sbagliato, come si vede (comando o test), e la correzione proposta. In cima: se il diff è
**deployabile così com'è** (sì/no e perché). In fondo: le tre cose che, se non sistemate, si vedranno
per prime in produzione.
