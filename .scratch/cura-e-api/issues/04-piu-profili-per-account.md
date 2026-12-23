Status: open
Type: task
Blocked by: 01

# 04 — Più profili per account: creare, rinominare, eliminare, attivare

## Perché

Con `MODI_ABILITATI=1` i profili sono **cinque caselle fisse**, materializzate pigramente: non
esiste alcuna rotta per creare, rinominare o eliminare un profilo. «Più profili per account» è
esattamente ciò che oggi manca, ed è anche la superficie che l'app esterna userà.

## Cosa deve uscire

- Rotte di anagrafica profili (create, rinomina, elimina, attiva), con `richiedeSessione` e
  **proprietà verificata**: un `profileId` dal client si accetta solo se è di quell'account.
  Dove vivono (sotto `/api/profilo`?) lo decide il ticket 01.
- Invarianti:
  - almeno un profilo per account;
  - l'ultimo non si elimina;
  - il **tipo non si cambia** dopo la creazione (stessa regola di `applicaImmutabilitaModo`);
  - il nome è libero (e l'emoji? lo decide 01).
- `risolviProfiloAttivo` semplificato secondo 01.
- Test: creazione, rinomina, eliminazione, ultimo profilo protetto, tipo immutabile, proprietà
  (A non tocca i profili di B).

## Cosa NON deve uscire

- Un endpoint che accetta `userId`/`userHandle` come identità: l'identità viene dalla sessione o
  dal token (ticket 08).

## Come si verifica

Suite verde; un account nuovo può avere due profili di tipo `generale` e uno `bambini`, e ognuno
ha la sua home.
