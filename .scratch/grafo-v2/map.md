# Mappa: il grafo che serve righe coese — clustering, accorpamento, popolarità

**Aperta**: 09/12/2026 · **Natura**: cambiamento sul posto, un ticket per volta, ognuno lascia il prodotto funzionante
**Origine**: la risposta di un Senior Engineer esterno (`rispsengraf.txt`) al handoff `yaca-grafo-handoff.md`,
più quattro decisioni prese dal proprietario il 09/12/2026.

## Destination

Un motore che serve **righe che sono un interesse**, non la media di semi lontani:

- il clustering produce **gruppi coesi** (coesione media > 0,30, nessuna coppia interna a 0,000) invece di
  componenti connesse nate da catene, e **non scarta** gli interessi piccoli;
- i semi che restano fuori non spariscono in silenzio: un `loved`/`liked` isolato ha una riga propria, un
  item di sola watchlist no (è un promemoria, non un interesse) — e questo è **dichiarato nel contratto**;
- la **popolarità non è più un unico γ uguale per tutti**: la rarità è corretta per l'età (un film del 2026
  non è raro) e la quota di «testa» è calibrata sull'utente, che guardi blockbuster o nicchia;
- **quante righe** lo decide il guadagno marginale, non un `n = 16` fisso;
- ogni parametro promosso ha accanto il suo **IC 95%** e il banco che l'ha deciso.

## Decisioni prese dal proprietario (09/12/2026)

1. **θ = 0,14 + guardia sulle coppie ≥ 0,16** (per `|C| = 2`; ≥ 0,14 per `|C| ≥ 3`).
   Motivazione misurata: sui 18 film reali il Correlation Clustering produce 6 gruppi a coesione 0,20–0,60 e
   **separa Harry Potter da AHX/Léon**, che era la richiesta esplicita. `Oppenheimer` (liked) e `Chien 51`
   (loved) restano isolati — la loro affinità massima è 0,133 — e ricevono una mini-riga propria.
   `Robin Hood / Alex Cross` (0,143) viene respinto **dalla guardia, per 0,017 di scarto**: il merito è della
   soglia, non della metrica, e va scritto nei parametri così.
2. **Via la passata residua**, dentro le mini-righe per `loved`/`liked` isolati (max 3, `cap = 20`, in coda).
   Un isolato in sola `library` **non** genera riga.
3. **Rarità corretta per età + popolarità calibrata per utente** (Steck 2018). `γ` si ri-misura sulla nuova
   rarità: il valore 0,50 era scelto su `vote_count` grezzo, che confonde età e nicchia.
4. **Budget dinamico** con stop a guadagno marginale (atteso 8–12 righe su profili ricchi).

## Ordine di lavoro (non è una decisione: è la dipendenza)

```
01 (Node)  ─────────────────────────────────────────────┐
02 (banco v2) ──┬── 03 (clustering) ──┬── 04 (mini-righe) ── 05 (selezione+ordine) ── 08 (accorpamento)
                │                     ├── 07 (naming)
                │                     └── 09 (cap library)
                └── 06 (rarità+calibrazione)                                  └────── 10 (parametri+docs)
```

**02 prima di 03**: senza il banco nuovo non sapremmo distinguere un miglioramento da un effetto. È la lezione
di questa sessione: `γ = 0,75` era stato scelto sul banco della *camminata* e quello delle *righe* l'ha
smentito (22,29% → 20,67%).

## Notes — regole che valgono per ogni ticket

- **Un ticket per volta, mai un big bang.** Il merge su `main` va in produzione da solo (CI → ghcr →
  Watchtower sul mate). Il grafo ha `mem_limit: 512m`: ogni misura di RAM si fa col container vero.
- **Il banco è l'arbitro.** Si promuove una modifica solo se l'IC 95% bootstrap non include lo zero su
  `2d_ndcg` o `efd_20`, **senza** degradare `recall_320` oltre −0,3 pp. I numeri vanno incollati nel ticket.
- **Il banco gira sul mate, con gli artefatti di produzione** (`/srv/yaca/services/graph/data`). Gli artefatti
  locali hanno sha diversa (`095b39…` contro `9badb7…`): i valori assoluti non sono confrontabili.
  I file utente Trakt per il campione sono in `/tmp/trakt_banco` (180 utenti, seed `20261208`).
- **Controlli negativi obbligatori in ogni tabella**: `POP-ONLY`, `RAND-CLUST` (stessi semi partizionati a
  caso, stessa PPR) e `SHUFFLED-SLOTS`. Senza `RAND-CLUST` non si sa quanto del recall viene dal clustering
  e quanto dalla sola diffusione.
- **Il profilo reale (`owner=REOZrGNRr3`) è uno smoke test, mai un set di calibrazione.** I suoi 18 film e 29
  serie sono il caso di debug; le soglie si scelgono sui 100 utenti Trakt.
- **Test**: `py -m pytest services/graph/tests -q` (baseline `128 passed, 5 skipped`) e `py -m pytest tests -q`
  (baseline `18 passed`). Il numero va incollato nel report, non ricordato.
- **Niente `scikit-learn`**: il container ha solo `numpy`/`scipy`/`pandas`/`pyarrow` (verificato: `import
  sklearn` → `ModuleNotFoundError`). Il codice del senior è già scritto per questo vincolo.
- **`getattr(P, "X", default) or default` non rappresenta lo 0** (bug pagato il 09/12/2026: due configurazioni
  del banco sembravano identiche). Usare un lettore che distingue `None` da `0`.
- **Ogni parametro nuovo o cambiato va in `parametri.py`** con stato, valore, IC 95% e il banco che l'ha
  deciso. `impronta()` cambia da sola e invalida le cache di Node; **tranne** `cachedProfileShelves` (ticket 01).
- **Il deploy del grafo non rinnova il manifest**: dopo un merge serve `docker compose restart app` sul mate,
  finché il ticket 01 non è dentro.

## Ticket

| # | titolo | stato | bloccato da |
|---|---|---|---|
| 01 | I due bug Node: `med` che collassa e la chiave del manifest | open | — |
| 02 | Il banco v2: metriche 2D, controlli negativi, profilo corto | open | — |
| 03 | Clustering: Correlation Clustering al posto di micro+macro+floor | open | 02 |
| 04 | Via la passata residua, dentro le mini-righe `loved`/`liked` | open | 03 |
| 05 | Selezione e ordine delle righe: greedy/MILP + Utility-MMR + budget dinamico | open | 03, 04 |
| 06 | Rarità corretta per età + popolarità calibrata per utente | open | 02 |
| 07 | Il nome viene da ciò che la riga ha in comune (keyword + tassonomia significativa) | open | 03 |
| 08 | Accorpamento: RBO, merge pre-PPR sui centroidi, attenuazione | open | 05 |
| 09 | Cap della watchlist: massa `library` ≤ 25% | open | 03 |
| 10 | Parametri e documentazione congelati con l'IC 95% | open | tutti |
| 11 | Le fixture pytest non dipendono più da una cache non versionata | open | — |
| 12 | Due capitoli della stessa saga sono lo stesso interesse (pre-merge su `COLL`) | open | 03 |
| 13 | Fusione di 03 + 04a + 07 in un solo ramo (i conflitti sono nel selettore) | open | 03, 04, 07 |

## Incidente del 09/12/2026 — `.cache/` e parte di `services/graph/data` svuotate

Durante l'integrazione del ticket 01, per far girare i test nel worktree ho creato due **junction** Windows
(`services/graph/data` e `.cache` → i bersagli nel checkout principale). `slaves integrate` ha poi tentato di
rimuovere il worktree: git ha **seguito le junction** e ha svuotato i bersagli prima di fallire con
`Invalid argument`.

**Perso (solo cache di sviluppo, nessun file versionato, nessun dato di prodotto):**
`collocatore/` (1,2 GB, artefatto locale del collocatore), `kw-tfidf/`, `assi-canone.npz`,
`keyword-bambini/`, `anime_mapping.json`, e tutta `.cache/` (1,3 GB di Trakt + DuckDB/Parquet TMDB locali +
MovieLens).

**Ripristinato dal mate** (`/srv/yaca/services/graph/data`, che è la fonte di verità degli artefatti serviti):
`assi-canone.npz`, `kw-tfidf/`, `keyword-bambini/`; e `.cache/trakt/users` con il **campione da 180 utenti**
(`/tmp/trakt_banco`, seed `20261208`) che è esattamente quello che il banco usa.

**Non ripristinabile:** i 4.452 utenti Trakt (Trakt risponde 403 sulla cronologia pubblica) → ticket 11;
`collocatore/` locale (rigenerabile offline); `.cache/tmdb` (ricopiabile dal volume `yaca_tmdb` del mate).

**Regola nuova, da non ripetere:** mai creare junction dentro un worktree che verrà integrato. Se i test
hanno bisogno dei dati, si copiano (o si usa `PYTHONPATH` verso il checkout principale), e le junction si
rimuovono **prima** di `slaves integrate`. Vale anche per `slaves gc`.
