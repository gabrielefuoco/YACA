Status: open
Type: task

# 28 — Gli artefatti offline del giro 7: TitleCoer, conflitto fra concetti, `broad`/`specific`

## Perché (i cinque difetti dei valutatori, misurati)

Dopo il giro 6 (48,0% buone / 33,5% vaghe / 18,5% sbagliate) restano cinque difetti, tutti d'accordo fra
i cinque valutatori:
1. **code di titoli estranei** (~10% delle righe): il nome è vero nei primi 5, poi la coda lo smentisce
   («Lupi mannari» con *Twilight*, «Gravidanza» con *Sissi*);
2. **intrusi da 1-2 semi**: «Documentari sportivi» con 12 film di finzione, «Robot» con uno stand-up
   special;
3. **etichette d'era sbagliate a metà** («Shōnen · anni 2000» con 5/12 del 2010+);
4. **doppioni nel profilo** (12+ coppie: «Natale»/«Storie di Natale», «Ecchi · Harem»/«Ecchi · Shōnen»);
5. **nomi-categoria vuoti** (~1 riga su 6): «Anime», «Seinen», «Romantico», «Natale», «Fantasy».

Questo ticket produce i **tre artefatti offline** che attaccano 2, 4 e 5 a costo zero di runtime.

## Cosa fare

### A. `TitleCoer(i, c)` + guardrail di genere (attacca 2)
Per ogni coppia `(titolo i, concetto c)` della matrice `X_concept`: il concetto è **confermato dal
quartiere** se almeno `TITLECOER_MIN_VICINI` (2) dei **top-20 vicini di co-visione** di `i`
(`vicini-top100`) portano lo stesso concetto. Altrimenti l'ingresso si azzera (nei titoli con grado di
grafo < 5: **esentati**, sono freddi e non hanno quartiere).
In più, **guardrail di genere** (se il genere TMDB è disponibile nel canone o si può derivare): un
concetto *documentario* pretende il genere Documentary; un concetto di finzione esclude Documentary,
`stand-up comedy`, `concert`, `making of`.

**Validazione obbligatoria (hold-out)**: 200 coppie `(titolo, concetto)` etichettate a mano (100 vere,
100 incidentali) — vanno costruite e salvate come artefatto con la procedura; `TitleCoer` deve
rimuovere **≥ 70%** delle incidentali perdendo **< 10%** delle vere. Se non passa, si alza/abbassa la
soglia e si riporta il numero vero.

### B. Mappa di conflitto fra concetti (attacca 4)
Per ogni coppia `(c_a, c_b)` nello stesso strato: **containment**
`C(a,b) = |K_a ∩ K_b| / min(|K_a|, |K_b|)`; se `C ≥ 0.40` i due concetti sono in conflitto: nel pool
può entrare **al massimo una** delle due righe (vince la più specifica). Esempi attesi dal report:
`Scuola di magia` vs `Magia e stregoneria`, `Storie di Natale` vs `Natale`, `Harem` vs `Ecchi`.

### C. Mappa `broad` / `specific` per strato (attacca 5)
Un concetto è **broad** se vale almeno una: (1) prevalenza nello strato > **7%**
(`|K_c ∩ strato| / |strato|`); (2) **dispersione interna** alta — similarità coseno media su `X_kw`
(tolta la colonna di `c`) fra coppie di titoli che portano `c` sotto il **30° percentile** dei
concetti; (3) **ruolo demografico/stagionale** dichiarato (`shounen`, `seinen`, `shoujo`, `josei`,
`christmas`, `holiday`).

## Accettazione

- Tre artefatti prodotti da **uno script riproducibile** in `services/graph/upstream/`, con `manifest`
  (sha256, conteggi, soglie): `x-concept-clean.npz` (o equivalente), `conflict-map.json`,
  `broad-specific.json`.
- Hold-out di A: rimozione ≥70% incidentali, perdita <10% vere — numeri nel report.
- Conflitto B: numero di coppie in conflitto per strato, con 10 esempi reali.
- Broad C: elenco dei `broad` per strato (attesi: `anime`, `fantasy`, `romantico`, `natale`, `shonen`,
  `seinen`), conteggi di prevalenza e dispersione.
- Il formato è consumabile dal runtime senza conversioni (indici di riga/colonna coerenti con
  `kw-tfidf`), e il test `test_gli_artefatti_del_giro7_hanno_la_forma_attesa` li verifica.

## File

`services/graph/upstream/{titlecoer-conflict-broad}.py` (nuovo), artefatti in `services/graph/data/`.
