Status: resolved
Type: task
Blocked by: 14

# 16 — L'istantanea diventa la home

## Perché

Finché `src/pool` non la legge, l'istantanea è solo un documento in Mongo. Il pool è il punto in
cui le righe diventano `assigned` (i cataloghi serviti) e `sharedState.shelves` (ciò che il
manifest dichiara): `src/pool/index.js` chiama `graphClient.scaffali(...)` e, con l'istantanea
viva, **non deve chiamarlo**.

## Cosa deve uscire

- Il pool, per un profilo con istantanea viva, serve **le righe dell'istantanea** (con i titoli
  dentro): niente chiamata al motore sul percorso di lettura, niente `ruota_pool`.
- Per un profilo senza cura (o senza istantanea): comportamento di oggi, identico.
- `shelfKey` / `chiaveCacheScaffali` includono l'id dell'istantanea — **solo** quando esiste e
  solo con il flag acceso: nessuna invalidazione globale per gli altri profili.
- `assigned[catalog_id]` per tutte le righe dell'istantanea (la regola del ticket 30 resta: il
  pool intero indicizzato, il manifest dichiara solo le righe della board).
- Rotazione giornaliera **spenta** sui profili curati; resta sui profili non curati.
- Test: profilo curato ⇒ nessuna chiamata a `graphClient.scaffali`; profilo non curato ⇒ identico
  a oggi; un'istantanea nuova cambia la chiave di cache.

## Cosa NON deve uscire

- Nessuna modifica al motore in questo ticket.
- Nessun ramo che chiede l'istantanea se `AGENT_API` è spento.

## Come si verifica

Test del pool con motore finto (non chiamato quando l'istantanea c'è); test di regressione sul
profilo non curato: stessa impronta di oggi.

## Esito

Fatto. Con `AGENT_API=on` e un'istantanea viva per il profilo, `src/pool` serve **le righe
dell'istantanea** e non chiama più il motore sul percorso di lettura.

- `src/cura/index.js` espone `istantaneaViva({ userId, profileId })`: legge dal modello
  dell'istantanea viva, restituisce le righe ordinate (solo `esito: 'ok'`; `null` se manca).
- `src/pool/istantanea.js` concentra la regola: flag `AGENT_API`, righe accese (`stato !==
  'spenta'`), righe con almeno un titolo, ordine `ordine`, medium della riga. Scelta nostra:
  una riga **spenta** non si serve né si dichiara (resta visibile in `/state`).
- `righeDelGrafo` (`src/pool/index.js`): se c'è l'istantanea viva, popola `assigned[catalog_id]`
  per tutte le righe servibili (mappando i titoli sul medium della riga, non su quello della
  richiesta), mette `sharedState.shelves` nell'ordine dato e non chiama `graphClient.scaffali`
  (né `library.semiDi`). `getHeroPool` salta anche il decadimento/alpha del giorno: la home
  curata resta ferma. Senza istantanea, o con `AGENT_API` spento, il percorso è quello di oggi.
- Cache: `chiaveCacheScaffali(base, istantanea)` aggiunge `::<id>` solo quando l'id esiste;
  `buildShelfCacheKey` già includeva `istantanea` (usato nei test); `toHeroDesc` /
  `buildSharedHeroCacheKey` / `cache.deriva('heroes')` includono l'id dell'istantanea come
  suffisso `_ist_<id>` solo quando c'è; la RAM degli scaffali salva l'istantanea sotto la
  chiave col suo id, raggruppando per medium.
- Test: `tests/istantaneaHomePool.test.js` (motore non chiamato, assigned/sharedState dalle
  righe, medium giusto, niente decadimento; profilo senza istantanea e flag spento con la
  stessa impronta di oggi; nuova istantanea ⇒ nuova chiave e nuova voce in RAM).
