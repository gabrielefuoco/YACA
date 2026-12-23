Status: resolved
Type: task
Blocked by: 01, 04

# 05 — Chiavi, cache e storia: tutto per profilo

## Perché

Tutto ciò che oggi dice «profilo» parla ancora la lingua delle modalità:
`chiaveCacheScaffali` (`src/cache/shelfKey.js`) è `${base}::${modo}`; `buildShelfCacheKey` ha
`modo` fra i campi; `TasteProfile` è per `(owner, context)`; `contestoCronologia`
(`src/library/reader.js`) con `MODI_ABILITATI=1` collassa su `'global'` (una copia sola).

## Cosa deve uscire

- `chiaveCacheScaffali`: la chiave è il **profilo** (niente `::modo`).
- `shelfKey`: `modo` esce dalla chiave canonica (e con esso `modoPerChiave`); entra l'id
  dell'istantanea quando esiste (ticket 16), come oggi fa `modo` solo a flag acceso.
- `TasteProfile` per `(owner, profilo)`.
- `contestoCronologia`: la storia torna **per profilo** (o per account, secondo il ticket 01).
- Test: due profili dello stesso account non si scambiano le righe; la chiave cambia quando
  cambia il profilo.

## Come si verifica

`grep -n "modoPerChiave\|::\${modo}" src/cache/shelfKey.js` vuoto; test della chiave scaffali
riscritti; `npm test` verde.

## Esito

Fatto.

- `src/cache/shelfKey.js`: `chiaveCacheScaffali(profiloId)` = l'id del profilo (nessun `::modo`, `modoPerChiave` cancellata); `buildShelfCacheKey` senza il campo `modo`; entra l'id dell'istantanea **solo quando esiste** (`istantanea`), così i profili senza istantanea restano sulla chiave di sempre (`CHIAVE_VERSIONE` resta 3);
- `src/library/reader.js`: `contestoCronologia(contesto)` torna a restituire l'id del **profilo** (via il collasso su `"global"`); `leggiOrdineLibreria`/`salvaOrdineLibreria` senza il ripiego sul profilo `global`;
- `TasteProfile`, `ProfileUiState`, `UserLibraryOrder`: via il `default: 'global'` dallo schema (un default farebbe rinascere l'id speciale a ogni scrittura distratta);
- `profileContext.fetchProfileContext`: niente più lettura del `TasteProfile` di `global`;
- `ProfileBuilder.syncStremioData`: **fan-out** su tutti i profili dell'account (`_contestiStremio` legge `AddonConfig.profiles`), con la guardia esistente di un documento per (titolo, profilo) e i contatori `$max`; Trakt resta sul profilo richiesto.

Test: `tests/profiloPerProfilo.test.js` (chiave = profilo, nessun `::`, `buildShelfCacheKey` senza `modo`, istantanea solo quando c'è, `contestoCronologia` per profilo, due profili non si scambiano le righe di manifest né di cache, fan-out su tutti i profili).

Verifica: `grep -n "modoPerChiave\|::\$\{modo\}" src/cache/shelfKey.js` vuoto; `npx jest` verde.
