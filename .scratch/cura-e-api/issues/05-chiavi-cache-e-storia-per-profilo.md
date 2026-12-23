Status: open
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
