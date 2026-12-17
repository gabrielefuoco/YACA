# Brief — review 2B: il codice del giro 2 regge, ed è deployabile?

## Goal

Rivedere il diff del giro 2 come un revisore severo: se questo codice va in produzione stasera, che
cosa si rompe? Il giro 1 aveva due bloccanti (nessun rollback, profili svuotati) trovati proprio qui.

## Dove

Repo `C:/Users/gabri/APP/YACA` (Windows, `bash`, **`py -3`**). Working tree **non committato**: giro 1 +
giro 2. Codice pre-giro-1 in `.scratch/tema-prima/prima/`, stato giro 1 in
`.scratch/tema-prima/snapshot-dopo/` (md5 verificati), quindi hai **tre** termini di confronto: `HEAD`,
`snapshot-dopo`, working tree.

Report da verificare: `C:/Users/gabri/.herdr/slaves/reports/b724c98b-3fc2-4721-9cce-2dad408fb652.md`.
Review B del giro 1 (i finding da ricontrollare uno a uno):
`C:/Users/gabri/.herdr/slaves/reports/09a54176-eb1a-436a-819b-c79b1889b7d8.md`.

```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```

## Cosa verificare

### Determinismo (bloccante) — il giro 1 l'ha passato, riconfermalo sul diff nuovo
1. `tema_riga`, `_maschera_nominabili`, il ripescaggio a gradini, `etichette_troppo_vicine`: ordini
   totali, nessun `set` iterato dove decide, nessun dict non ordinato che finisce in un nome. Due run
   con `PYTHONHASHSEED` diversi → dump identico.

### I due bloccanti del giro 1 sono chiusi davvero?
2. **B1 (rollback)**: `RIGHE_DA_TEMA=False` deve lasciare i nomi dove il tema c'è. Verifica sul codice
   **e** su una corsa: quante righe restano senza nome? Se il flag spento degrada ancora (0 nominate
   su un profilo), il bloccante è aperto.
3. **B2 (profili svuotati)**: 13 → 5 profili sotto 12 righe. Il pavimento è `min(6, RIGHE_PAVIMENTO)`
   per una chiamata mono-medium. Verifica il caso limite: un profilo con **1 seme** in un medium, un
   profilo con tutti i semi `library`, un profilo con 8 semi. Quante righe escono? Il ripescaggio può
   creare un ciclo (riga ripescata → nuovo scarto → rientro)?

### Contratti e regressioni
4. La guardia ora è **dopo** la nomina finale: cerca i percorsi in cui la nomina finale può ancora
   cambiare il nome dopo la verifica (l'ordine delle chiamate a `assegna_etichetta_cluster` in
   `scaffali`). Se ne trovi uno, il buco non è chiuso.
5. `servizio.py`: `KW_TFIDF_DIR` letto a ogni chiamata invece che all'import. Verifica (a) che non
   rallenti percorsi caldi (è in `/health`? in `scaffali`?), (b) che il default non cambi quando la
   variabile è assente, (c) che il test che prima passava solo per caso ora passi per la ragione giusta.
6. `_matrice_keyword_condivise` ora **sempre densa**: con 500 semi sono 250 KB per chiamata, ma il
   chiamante la usa su `n` semi. C'è un caso in cui `n` è grande (profilo da 500 semi, es. cronologia
   completa)? Misura il costo su `.scratch/payload-warnok.json` (476 semi) prima e dopo.
7. `test_ogni_parametro_ha_un_lettore` con 80 orfani congelati: è un cricchetto utile o un test che
   passerà per sempre? Il test legge i parametri dall'AST o da una lista scritta a mano?
8. Le **rimozioni** del ticket 12: dopo aver tolto `nomina_da_keyword*`, il percorso di naming ha un
   solo punto di verità? Resta codice raggiungibile solo dai test (il report ammette che
   `nomina_da_keyword` resta «per i test»)? Un test che difende una funzione morta è un test da
   rifare, non una funzione da tenere.
9. Frontend: `CatalogItem.tsx` + `types/index.ts`, e il test che legge il `.tsx`. Il badge `tema →
   Argomento` è coerente con la dizione italiana del resto (Tassonomia/Saga/Parole chiave)? Il
   `npm run build`/`tsc` passa? (Se non c'è toolchain frontend, dillo.)

### Qualità
10. Il diff è leggibile? `tema_riga` è una funzione sola con un docstring che dice **perché**? Il
    commento della guardia è vero? Ci sono parametri nuovi non dichiarati?
11. `docs/RECOMMENDATION_GRAPH.md` §8 e `CHANGELOG.md`: le affermazioni nuove sono vere rispetto al
    codice? (Il giro 1 aveva lasciato documenti falsi.)

## Regole

- **Non modificare il codice di produzione.** Script in `.scratch/tema-prima/review2B/`.
- Niente commit, deploy, SSH.
- Ogni finding con file:riga, come si vede, correzione proposta.

## Cosa riportare

Elenco di finding per gravità (bloccante / da correggere / cosmetico). In cima: **deployabile sì/no** e
perché. In fondo: le tre cose che si vedranno per prime in produzione.
