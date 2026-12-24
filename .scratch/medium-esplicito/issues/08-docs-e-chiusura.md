Status: resolved
Type: task
Blocked by: 01, 02, 03, 04, 05, 06, 07

# 08 — Documentazione, changelog, chiusura della mappa

## Perché

Ogni sezione dell'handoff chiede che `docs/CURA_AND_AGENT_API.md` dica la verità nuova, e la
convenzione del repo vuole il changelog e la mappa chiusa con l'esito.

## Cosa deve uscire

- **`docs/CURA_AND_AGENT_API.md`**:
  - §4.1 `/auth`: `profiles[].attivo` e `tipo` normalizzato nell'esempio;
  - §4.4 `/seeds`: `medium` e `chiave` (tabella + esempio JSON);
  - §4.5 `/rows`: `semiChiavi` (tabella + esempio; togliere «senza il campo interno `semiChiavi`»);
  - §4.7 `PUT /cure` e §6 (tabella delle 10 operazioni): le due forme dei semi (numero e chiave
    tipizzata), la precedenza di risoluzione (profilo → ambiguo 400 → indice movie→tv → 400),
    duplicato canonico, `idSepara` v2, operazioni restituite nella forma inviata;
  - §6 «Cosa succede a `rowId`»: la nota del ticket 07 (può cambiare fra compilazioni; leggere
    `/rows` prima di scrivere);
  - §4.11 `/signals`: la forma tipizzata / `medium` (ticket 06);
  - §8: i campi della scheda meta (genres, runtime, trailers) e il bump a `meta_v3` (ticket 04);
  - §11.1: i semi tipizzati arrivano al motore come chiavi canoniche, contratto invariato.
  - Ogni `file:riga` citato verificato (i numeri cambiano con il codice nuovo).
- **`docs/CHANGELOG.md`**: voce del 24/12/2026 con quello che cambia per l'agente e i due bug/regole
  (medium esplicito, semi tipizzati, meta Tier 1, `attivo` in `/auth`, `signals` tipizzato).
- **`map.md`**: sezione **Esito** in fondo (cosa è in main, commit, come verificato, cosa resta
  fuori: rowId stabile e indice `WatchHistory` per tipo).
- I ticket 01–08: `Status: resolved` + `## Esito` (gli 01–07 li chiudono i loro autori; l'08 chiude
  sé stesso).

## Cosa NON deve uscire

- Un documento per ticket. Nessuna modifica al codice.

## Come si verifica

Nessun link morto in `docs/INDEX.md`; i `file:riga` citati esistono; chi legge il documento trova i
campi nuovi.

## Esito

- Aggiornato `docs/CURA_AND_AGENT_API.md`: §1, §2, §3, §4, §4.1 (`/auth` con `profiles[].tipo` e `attivo`), §4.4 (`/seeds` con `medium` e `chiave`), §4.5 (`/rows` con `semiChiavi` e ripiego `chiaveDaMedium`), §4.7 (`PUT /cure`), §4.8 (`semiChiavi` in `/compile`), §4.11 (`/signals` tipizzato / `medium`), §6 (tabella operazioni, precedenza e `400` semi tipizzati/numerici, `idSepara` `v2|`, nota sul `rowId` del motore instabile, esempio con chiavi tipizzate), §7, nuova §8.1 (meta Tier 1: `genres`, `runtime`, `trailers` + `meta_v3`), §9, §11.1 (semi tipizzati come chiavi canoniche, contratto invariato), §12. Verificati e riallineati tutti i `file:riga` spostati.
- Aggiornato `docs/CHANGELOG.md` con la voce del 24/12/2026 per `medium-esplicito`.
- Aggiornato `.scratch/medium-esplicito/map.md` con la sezione **Esito (24/12/2026)** (cosa è in main, commit, verifica, cosa resta fuori dalla mappa).
- Solo documentazione: nessuna modifica a `src/`, `services/`, `tests/`.
