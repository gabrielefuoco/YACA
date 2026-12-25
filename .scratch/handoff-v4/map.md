# Mappa — Handoff v4: dopo il secondo test utente reale (profilo «Film e serie»)

## Destination

Chiudere gli otto punti dell'handoff v4 dell'altro repo
([`handoff-v4.md`](handoff-v4.md), 25/12/2026, dal secondo test utente reale — 5 chat film,
profilo «Film e serie», tutti confermati dal vivo): **l'intento utente sul cluster motore non si
perde** quando il cluster rigenera, la **riconciliazione non brucia la `versione`**, la **ricerca
titoli trova anche le serie** e ha una forma unica, i **semi sbagliati si neutralizzano**
(ignora/override) e la libreria è normalizzata, i **semi nelle letture portano i metadati**,
la **cura si scrive in delta**, più i minori e l'addendum (`riga.semiMotore`).

## Notes

- Fonte: [`handoff-v4.md`](handoff-v4.md) (copia locale, così i worktree la vedono).
- I ticket di codice **non toccano `docs/`**: `docs/CURA_AND_AGENT_API.md`, `CHANGELOG.md` e
  l'Esito li fa il ticket 08, dopo il merge di tutti.
- Ondate: prima i punti indipendenti (01+07, 03, 04+05); poi **02+06** (`Cura`/`compila.js`
  come il punto 01 → dopo il suo merge); poi **08** docs; verifica viva; deploy.

## I punti dell'handoff → ticket

| § | cosa | ticket |
|---|---|---|
| 1 + 7 (parte) | il cluster rigenerato eredita `stato`/`nome`/`posizione`; `righeMotoreNonRispettate`; `righeMotore` diff in `/compile`; `riga.togli` su riga motore idempotente; `migrazioniRighe` in `/istantanee` | [01](issues/01-lineage-cluster-motore.md) |
| 2 | la riconciliazione automatica non brucia `versione` (revisione separata) + diagnosi del `409` + `GET /cure/storico` | [02](issues/02-versione-e-migrazione.md) |
| 3 | ricerca titoli: film **e serie**, forma unica, prestazioni | [03](issues/03-ricerca-titoli.md) |
| 4 | semi ignorati + override di medium + libreria normalizzata con diagnostica + ingest Stremio | [04](issues/04-semi-ignorati-override-libreria.md) |
| 5 | metadati dei semi (`generi`, `anno`, `voto`, `anime`) in `/seeds` e `/rows` | [05](issues/05-metadati-semi-letture.md) |
| 6 | cura in delta (`PATCH /cure`) + limite operazioni 60 + `riga.aggiungi`+`riga.unisci` atomici | [06](issues/06-cura-delta.md) |
| addendum | `riga.semiMotore`: togliere un seme non risolvibile nell'indice, array vuoti omessi, idempotenza; `righeOrfane` senza righe agente rimosse | [07](issues/07-addendum-semimotore.md) |
| — | documentazione, changelog, chiusura | [08](issues/08-docs-e-chiusura.md) |

## Not yet specified

- Niente: tutti i punti dell'handoff sono decisi. Restano solo da fare.

## Out of scope

- Frontend, LLM in YACA, dipendenze nuove.
- I punti lato plugin/app dell'agente (`film-v4/issues/`: `segna_gusto` fail-closed, risposte
  compatte, batch, paginazione, ecc.): vivono nell'altro repo.
- Il ri-tagging della cronologia Stremio già risolta male oltre a quanto serve per §4 (override
  e diagnostica, non un ricalcolo massivo).

## Esito (25/12/2026)

Tutti gli otto ticket (01–08) sono **risolti** su `main`:

- **Commit di merge**:
  - `d9c3cf54` — ticket 01 + 07 (lineage cluster motore, diff/non-rispettate, addendum `riga.semiMotore`, `righeOrfane`)
  - `fadeb7e9` — ticket 04 + 05 (semi ignorati/override `ProfileSeedRule`, libreria normalizzata + fix ingest Stremio, metadati Tier 1 con cache e `POST /semi/dettagli`)
  - `f71a36c9` — ticket 03 (ricerca titoli film+serie, forma unica, `medium`, cache `ricerca_titolo` e timeout TMDB 4 s)
  - `658aa35e` — ticket 02 + 06 (`versione` separata da `revisioneMigrazione`, diagnosi `409`, `GET /cure/storico`, `PATCH /cure` delta, limite 60 operazioni)
- **Documentazione (ticket 08)**: aggiornati `docs/CURA_AND_AGENT_API.md` (tutte le nuove rotte, campi, limiti e `file:riga` verificati), `docs/CHANGELOG.md` (voce del 25/12/2026) e questo `map.md`.
- **Verifica**: test unitari/integrazione dei ticket 01–07 verdi (`tests/lineageEAddendumV4.test.js`, `tests/versioneECuraDeltaV4.test.js`, `tests/ricercaTitoliTicket03.test.js`, `tests/v4SemiIgnoraOverrideLibreria.test.js`, `tests/v4MetadatiSemiLetture.test.js`); verifica automatica dei link relativi, riferimenti `file:riga` e presenza dei nuovi campi in `docs/CURA_AND_AGENT_API.md`.
- **Cosa resta**: verifica viva su produzione/staging (in particolare latenza ricerca su parquet reali e ri-test con le 4 query del ticket 03) e deploy.
