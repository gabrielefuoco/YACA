# Mappa — Handoff v5: dopo il test sul pannello (profilo «Film e serie», 25/12/2026)

## Destination

Chiudere i quattro punti dell'handoff v5 dell'altro repo
([`handoff-v5.md`](handoff-v5.md), 25/12/2026, dal test reale sul pannello di FuegoLAB dopo il
rilascio v4): le **righe del motore spente** tornano **anteprimabili** e si possono
**nascondere** (in modo reversibile), la **libreria** si può correggere/rimuovere con diagnostica
delle risoluzioni sospette e dei titoli ambigui, `/rows?dettagli=1` porta i **dettagli dei titoli
serviti** (non solo dei semi) e le card dell'anteprima dicono `anime`, più i minori.

## Notes

- Fonte: [`handoff-v5.md`](handoff-v5.md) (copia locale, così i worktree la vedono).
- I ticket di codice **non toccano `docs/`**: `docs/CURA_AND_AGENT_API.md`, `CHANGELOG.md` e
  l'Esito li fa il ticket 06, dopo il merge di tutti.
- Ondate: **01+02+04+05** (righe: cura, anteprima, istantanee) e **03** (libreria: override,
  sospette, ambigui) in parallelo su due worktree; poi **06** docs; verifica viva; deploy.

## I punti dell'handoff → ticket

| § | cosa | ticket |
|---|---|---|
| 1a + 3 (parte) | anteprima di una riga spenta (`spenta: true`, card dai `titoli` dell'istantanea, `anime` nelle card), errore strutturato `riga_spenta` se non ci sono titoli, `anteprimabile` in `/rows` | [01](issues/01-anteprima-riga-spenta.md) |
| 1b | nascondere/eliminare una riga motore spenta in modo reversibile (`riga.nascondi`), esclusa da `/rows`, `/compile`, manifest | [02](issues/02-nascondi-riga-motore.md) |
| 2 | libreria: override/rimozione item, `risoluzioniSospette` in `/state`, diagnostica `titolo-ambiguo` nell'ingest, documentare `ignora_seme` | [03](issues/03-libreria-override-sospette.md) |
| 3 | `titoliDettagli` in `/rows?dettagli=1` (dettagli dei titoli serviti, non solo dei semi) + `anime` nelle card dell'anteprima | [04](issues/04-dettagli-titoli-serviti.md) |
| 4 (e 3b) | minori: `/rows` di riga spenta legge comunque i `titoli`; `/istantanee` porta `stato`/`origine` per riga; test | [05](issues/05-minori-rows-e-istantanee.md) |
| — | documentazione, changelog, chiusura | [06](issues/06-docs-e-chiusura.md) |

## Not yet specified

- Niente di bloccante: tutte le richieste dell'handoff sono decidibili. Le scelte di forma
  (nome esatto del campo `anteprimabile`, forma di `riga.nascondi`, rotta di override libreria)
  le dichiara chi implementa nel proprio `## Esito` e in `docs/`.

## Out of scope

- Frontend (`frontend/`), LLM in YACA, dipendenze nuove.
- Il pannello di FuegoLAB (vive nell'altro repo).
- Ricalcolo massivo della cronologia Stremio già risolta male: serve solo override/rimozione e
  diagnostica.

## Nota di verità (dall'handoff v5)

- `POST /api/configurazione/anteprima` con l'`id` di una riga motore spenta oggi risponde
  `404 non_trovato — Catalogo sconosciuto: yaca_5ce9573d88_series`.
- `riga.togli` su riga motore spenta oggi è idempotente (la rimette solo `spenta`), quindi una
  riga motore spenta non si può eliminare né nascondere.
- `GET /rows` espone `stato: "spenta"`, `catalog_id`, `semiChiavi`, `semiDettagli`,
  `titoli` (senza metadati).
- Il modello `ProfileSeedRule` (`kind: 'ignora' | 'override'`) esiste già (`src/library/models/`).

## Esito (25/12/2026)

Tutti i ticket 01–06 sono chiusi e integrati su `main`:

- **Ticket 03 (libreria: override, rimozione, `risoluzioniSospette`, `titolo-ambiguo`)**: merge `f9772934` (`tests/v5LibreriaOverrideSospette.test.js`).
- **Ticket 01, 02, 04, 05 (anteprima riga spenta + `riga_spenta` + `anime` + `anteprimabile`, `riga.nascondi`, `titoliDettagli`/`titoliTotale`, `stato`/`origine` in `/istantanee`)**: merge `a470304a` (`tests/v5RigheEAnteprima.test.js`, aggiornamento `tests/lineageEAddendumV4.test.js`).
- **Ticket 06 (documentazione e chiusura)**: aggiornati `docs/CURA_AND_AGENT_API.md`, `docs/CHANGELOG.md`, questa mappa e il ticket 06; verificati link relativi, riferimenti `file:riga` (`bad=0`) e presenza di tutti i nuovi termini.

### Verifica

- Solo documentazione nel ticket 06: nessuna modifica a `src/`, `services/`, `tests/`, `scripts/`.
- Controllo automatico su `docs/CURA_AND_AGENT_API.md` e `docs/CHANGELOG.md`: link relativi validi, `file:riga` verificati sul sorgente corrente, tutti i termini v5 presenti.

### Cosa resta

- Deploy di `main` sul server e verifica viva sul pannello di FuegoLAB.
