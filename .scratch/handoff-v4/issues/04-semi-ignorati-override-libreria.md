Status: open
Type: task
Blocked by: —

# 04 — Semi ignorati, override di medium, libreria normalizzata

## Perché

Nel profilo «Film e serie» c'è `tv:12477` **«Fourth Reading»** (News, senza anno/poster) accanto a
`movie:12477` **«La tomba delle lucciole»**: è l'item Stremio del film risolto sul medium sbagliato.
Non c'è modo di neutralizzarlo (`togli_gusto` cancella solo i segnali `agent`, il segnale Stremio
resta e conta). E `GET /api/profilo/libreria` restituisce `itemId` in formati misti (`tmdb:79788`,
`kitsu:42241`, `tt0252985`, `tmdb:movie:671` — doppio prefisso). Specifica:
[`../handoff-v4.md`](../handoff-v4.md) §4.

## Cosa deve uscire

1. **Semi ignorati per profilo**:
   - `POST /api/agent/v1/signals/ignora { chiave: "tv:12477", motivo?, profileId? }`,
     `DELETE /api/agent/v1/signals/ignora?chiave=&profileId=`;
   - gli ignorati si vedono in `GET /seeds` e `GET /state` (`ignorati: [{chiave, titolo?, motivo?,
     il}]`);
   - un seme ignorato **non è un semi**: non compare in `semi`, non conta nei totali, non alimenta
     righe né motore — ma resta in cronologia raw.
2. **Override di medium**: `POST /api/agent/v1/signals/override { da: "tv:12477", a: "movie:12477" }`
   (o `chiave` + `medium` corretto) che corregge la risoluzione di un item Stremio sbagliato, con
   effetto su `/seeds` e sulle righe.
3. **Libreria normalizzata + diagnostica**: `GET /api/profilo/libreria` con `itemId` canonico
   (`movie:<id>`/`tv:<id>`) e campi `tmdbId`, `medium`, `fonte` (`stremio`|`yaca`),
   `risoluzione: { ok, motivo? }`; un `itemId` con doppio prefisso o tipo incoerente (News per un
   film) va segnalato (`risoluzione.ok=false`) e non deve entrare nei semi senza avviso.
   **Sistema l'ingest Stremio** che ha prodotto `tv:12477` (l'item del film risolto su tv).
4. Test: ignora → sparisce da `/seeds` e `/state`; override → `movie:12477` presente, `tv:12477` no;
   libreria con `itemId` canonico e diagnostica; l'ingest non produce più l'item sbagliato.

## Cosa NON deve uscire

- Nessun `docs/` (ticket 08). Niente frontend. Non toccare `src/cura/compila.js` (usa i semi come
  li dà `raccoltaSemi`/libreria).

## Come si verifica

`npx jest` verde + test nuovi; prova viva su db prova con `tv:12477`/`movie:12477`.
