Status: resolved
Type: task
Blocked by: 01

# 03 — Le leve dei tre tipi

## Perché

Oggi `derivaLeve(modo)` traduce cinque modalità in leve (`medium`, politica anime, kids). Domani i
tipi sono tre, e sono la **sorgente unica** delle leve: nessun consumatore deduce il tipo dai
booleani, e i booleani non si scrivono a mano.

## Cosa deve uscire

- `derivaLeve(tipo)` per i tre tipi:
  - `generale` → `medium: null` (film **e** serie insieme, come prima delle modalità), politica
    anime da decidere (inclusi? esclusi? la vecchia `generale` = tutto), `kids: false`.
  - `anime` → `medium: null`, politica anime `only` in uscita; i semi restano tutta la storia
    (decisione del ticket 11 di `profili-e-identita`: il modo restringe l'uscita, non l'ingresso).
  - `bambini` → `kids: true`; **isola anche i semi** (storia filtrata ai contenuti per bambini:
    non è gusto, è sicurezza).
- Decisione scritta nel ticket: cosa significa `generale` per gli anime (inclusi o esclusi).
- Test: `derivaLeve` dei tre tipi; un profilo `anime` non perde i semi non-anime; un profilo
  `bambini` non usa la storia horror del genitore.

## Come si verifica

Test dedicati su `derivaLeve` e sul pool (leve lette dal tipo, mai da booleani scritti a mano);
home `generale` bit-identica a prima a parità di semi.

## Esito

Fatto. `src/profile/tipo.js` è la sorgente unica:

- `derivaLeve(tipo)` per `generale | anime | bambini` restituisce `{ medium: null, anime, kids, isolaSemi }` (copia: la tabella è congelata);
- **decisione scritta**: `generale` include gli anime (`anime: 'neutral'`, come la vecchia modalità generale = tutto); `anime` porta `anime: 'only'` in uscita e **non** tocca i semi; `bambini` porta `kids: true` **e** `isolaSemi: true`;
- `isolaSemi` è consumato da `library.semiDi` (`isolaSemi: true` ⇒ niente lettura della libreria condivisa dell'account: i semi vengono solo dalla storia del profilo) e viaggia nel contesto (`ctx.isolaSemi`) e nelle chiamate del pool/resolver/candidati;
- `conformeAlTipo(catalog, leve)`, `selettoriDaLeve`, `tipoDiProfilo`, `isTipoValido` completano il modulo;
- il pool (`src/pool/index.js`), il resolver scaffali (`src/stremio/shelvesResolver.js`), il contesto (`src/profile/context.js`), il catalogHandler e il manifest leggono le leve dal tipo, non da booleani scritti a mano.

Test: `tests/tipo.test.js` (tabella dei tre tipi, tre tipi e non cinque, copia, selettori come proiezione, pool che legge il tipo, `generale` include gli anime, `anime` non perde i semi, `bambini` isola i semi) e `tests/semiIsolatiBambini.test.js` (`semiDi` con `isolaSemi` non legge la libreria dell'account).

Verifica: `npx jest` verde; la home di un profilo `generale` resta bit-identica a parità di semi (stessa chiave scaffali di prima del cablaggio: `tests/modiWiring` la fissava, ora la fissa `tests/profiloPerProfilo`).
