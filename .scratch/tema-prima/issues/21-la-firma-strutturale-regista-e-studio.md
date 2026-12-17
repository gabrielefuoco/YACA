Status: open
Type: task

# 21 — La firma strutturale: regista e studio come prova del nome

## Perché (misurato)

La riga dei film d'animazione del profilo reale si chiama **«Anime»** e non *Animazione d'autore*
perché TMDB **non tagga Ghibli** come `hand drawn animation` / `adult animation`. Ho provato ad
allargare il vocabolario del tema alle keyword della tassonomia (monkeypatch, 10 righe): **nessun
cambiamento** — la testa porta `adult animation` in **2 su 5**, quindi la voce, giustamente, non
passa la verifica.

Ma i **registI** sono un fatto esatto, e `DIR` è **già nel canone**:

| titolo in testa alla riga | regista (`DIR`) | `adult animation` |
|---|---|---|
| Il mio vicino Totoro | Miyazaki (608) | no |
| Princess Mononoke | Miyazaki (608) | sì |
| Pioggia di ricordi | Takahata (628) | no |
| La storia della principessa splendente | Takahata (628) | no |
| Tokyo Godfathers | Kon (40333) | sì |

→ **4 su 5** dei primi titoli sono Miyazaki o Takahata: `Animazione d'autore` è vera **su un fatto**,
non su un tag mancante. Il segnale più forte che la voce aveva (`studio ghibli` nella `firma`) era
stato cancellato perché `firma` legge solo keyword: uno studio non è una keyword, è una casa di
produzione.

## Cosa fare

1. **`TaxonomyEntry`**: nuovi campi `directors: frozenset[int] | None` (id TMDB) e
   `companies: frozenset[int] | None`. Il predicato della voce diventa una disgiunzione tipizzata:
   *struttura obbligatoria* (medium/anime/adulto/lingua/paese) **AND** *almeno una prova* fra
   `keywords`/`firma` (≥ soglia) **OPPURE** `directors` **OPPURE** `companies`.
2. **Sidecar** `services/graph/data/tmdb-studi.json` (formato `{"movie:129": [company_id, …]}`),
   prodotto da `services/graph/upstream/estrai-studi.py` dai parquet TMDB, con `manifest` (sha256,
   conteggi). Stesso schema di `tmdb-lingue.json`.
3. **Lista curata, piccola e dichiarata** (non inventata a runtime): 5-6 voci con regista/studio —
   *Animazione d'autore* (Miyazaki 608, Takahata 628, Kon 40333, Shinkai 128211?, Hosoda 128202? —
   **gli id vanno letti dal canone, non indovinati**: lo script li risolve per nome dai titoli),
   *Classici d'autore*, *Blockbuster d'azione*, *Autore contemporaneo*. Ogni voce aggiunta deve
   portare nel report la sua copertura misurata.
4. **La verifica del nome** (`confermato`, ticket 20/giro 3) deve accettare il canale strutturale:
   un titolo «conferma» la voce se ha una keyword della voce **o** se il suo regista/studio è in
   quelli della voce. La tabella congelata dell'audit va estesa di conseguenza, **senza** leggere
   `sh.tema`.

## Accettazione

- Profilo reale, film: la riga dei film d'animazione si chiama **Animazione d'autore** (o
  `Anime · Animazione d'autore` se il prefisso ci sta), confermata **≥3/5** col canale strutturale,
  e i film sono 3 nominate su 6 (oggi 2).
- Banco: nessuna regressione su `HeadPrecision@5 ≥3/5` (92,1% → non sotto 90%) e righe servite ≥ 700.
- Ogni voce con `directors`/`companies` nuova: la sua copertura in testa misurata e riportata;
  nessuna voce nuova senza ≥2 righe di evidenza su almeno 3 profili.
- `test_la_voce_si_verifica_anche_col_regista`, `test_un_regista_fuori_lista_non_conferma`,
  `test_il_sidecar_degli_studi_ha_la_forma_attesa`.

## File

`services/graph/tassonomia.py` (`TaxonomyEntry`, `valuta_cluster`, `confermato`),
`services/graph/canon.py` (leggere il sidecar), `services/graph/upstream/estrai-studi.py` (nuovo),
`services/graph/data/tmdb-studi.json` (artefatto), `.scratch/tema-prima/audit-predicati.json`
(rigenerata).
