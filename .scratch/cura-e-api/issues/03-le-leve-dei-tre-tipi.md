Status: open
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
