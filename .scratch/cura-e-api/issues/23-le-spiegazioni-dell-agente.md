Status: open
Type: task
Blocked by: 19

# 23 — Le rotte dell'agente: `/explain` e `/neighbors`

## Perché

Il ticket 19 dà al motore `POST /spiegazione` (i contributi per seme). All'agente servono due
rotte che rispondono alle due domande in chat: «perché questo titolo è in questa riga?» e «chi
somiglia a questo titolo?». La seconda è quasi solo un passaggio su `/vicini`, che esiste già.

## Cosa deve uscire

- `POST /api/agent/v1/explain` — body:
  `{ profileId?, candidato: { tmdbId, medium? } | tmdbId, rowId?, semi?: [tmdbId] }`
  - se c'è `rowId`: i semi sono quelli della **riga dell'istantanea viva** (dalla porta di
    `src/cura`); riga inesistente o nessuna istantanea ⇒ 404 `non_trovato`;
  - altrimenti `semi` (non vuota) ⇒ 400 `richiesta_non_valida` se manca;
  - il medium dei semi si risolve dall'indice (come fa `/signals`), non si inventa;
  - chiama `POST /spiegazione` via `graphClient.spiegazione(...)` (nuova funzione nel client,
    additiva);
  - risposta: `{ versioni, punteggio, contributi: [{ tmdbId, titolo, peso, attivazione,
    contributo }] }`, titoli dall'indice esistente, ordinati per `contributo` decrescente;
  - motore giù ⇒ 503 `motore_giu`.
- `GET /api/agent/v1/neighbors?tmdbId=&k=20&medium=&profileId=` — chiama
  `graphClient.vicini({ semi: [{ tmdbId, medium }], medium, cap: k })` e arricchisce i titoli
  dall'indice: `{ versioni, titoli: [{ tmdbId, titolo, medium, punteggio }] }`. `k` con un tetto
  dichiarato (non 10.000).
- Tutte: `richiedeSessione` (Bearer o cookie), `profileId` verificato come dell'account
  (altrimenti 404 `non_trovato`), guardia `AGENT_API`, errori `{ error: { code, message } }`.

## Cosa NON deve uscire

- Nessun sidecar di canali, nessuna seconda camminata sul grafo.
- Nessun accesso diretto a `WatchHistory` da fuori `src/library`; i semi della riga si leggono
  dalla porta di `src/cura`.

## Come si verifica

Test jest con `graphClient` finto: `explain` con `rowId` (semi dalla riga), con `semi` espliciti,
senza né l'uno né l'altro ⇒ 400; contributi ordinati; `neighbors` con `k` e titoli arricchiti;
isolamento A/B; `AGENT_API` spento ⇒ 404; senza Bearer ⇒ 401; motore giù ⇒ 503.
`npx jest` verde (le 3 suite rosse preesistenti a parte).
