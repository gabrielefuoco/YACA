Status: resolved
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

## Esito

Fatto. `src/profile/anagrafica.js` + rotte in `src/api/profilo.js`:

| rotta | cosa fa |
|---|---|
| `GET /api/profilo/profili` | elenco dei profili dell'account (id, nome, emoji, tipo, chi è attivo) |
| `POST /api/profilo/profili` | crea (`nome` obbligatorio, `emoji`, `tipo` ∈ `generale|anime|bambini`); non attiva |
| `PATCH /api/profilo/profili/:profileId` | rinomina (`nome`/`emoji`) e/o cambia `tipo` |
| `DELETE /api/profilo/profili/:profileId` | elimina (e pulisce gusto/storia del profilo) |
| `POST /api/profilo/profili/:profileId/attiva` | attiva (decide cosa Stremio serve) |

Invarianti: almeno un profilo (l'account nuovo nasce con «Generale» in `UserConfig.saveUser` e nel cold start del login); **l'ultimo non si elimina** (400 `richiesta_non_valida`); **il tipo si può cambiare** (ticket 01 §2 — il ticket 04 diceva immutabile, vince il 01): cambiarlo butta l'istantanea viva, la cura resta — quando le istantanee esisteranno (ticket 12–16) l'aggancio è dentro `cambiaTipoProfilo`, con il commento al suo posto; **proprietà verificata**: l'addonUuid viene dalla sessione (`req.utenteId`), un `profileId` di un altro account è 404 `non_trovato`; ogni scrittura che cambia il manifest ricalcola l'impronta e alza `configVersion` + `pendingStremioResync` (stessa catena di prima).

Id: `nanoid` opachi (`profiloDiPartenza`), niente più `global` né `modo_*`; `risolviProfiloAttivo` ridotto a `requested → activeProfileId → primo` con un id di ripiego stabile di processo quando non c'è documento.

Test: `tests/anagraficaProfili.test.js` (creazione, rinomina, cambio tipo, eliminazione con passaggio dell'attivo, ultimo protetto, proprietà A/B, attivazione, tipo invalido 400).

Verifica: `npx jest` verde; un account con due profili `generale` e uno `bambini` ha due home distinte (manifest per profilo in `tests/profiloPerProfilo.test.js`).
