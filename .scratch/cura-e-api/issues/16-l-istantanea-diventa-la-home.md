Status: open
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
