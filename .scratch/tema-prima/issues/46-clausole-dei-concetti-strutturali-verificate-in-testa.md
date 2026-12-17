Status: open
Type: task

# 46 — Le clausole dei ConcettiStrutturali vanno verificate in testa (e `Anime sportivi` vuole `anime=True`)

## Perché (regressione del giro 11, misurata)

Tornata in cieco del giro 11 (596 righe): **63,5% B / 26,1% V / 10,4% S**, contro 71,5 / 23,4 / 5,0
del giro 10. Deel 62 righe SBAGLIATE elencate dai valutatori, **oltre metà vengono dai concetti
nuovi di `X_struct`** (ticket 43):

| concetto | S | esempio di motivo |
|---|---|---|
| **Commedie britanniche** | **13** | «metà titoli non britannici (ఆర్య 2, Harry e Sally)»; «sono commedie russe» |
| **Drammi francesi** | **10** | «zero film francesi: è indie americano anni 90-2000»; «sono film norvegesi» |
| **Anime sportivi** | **8** | «11/12 serie **live-action** sportive, un solo anime (Free!)» |
| Thriller spagnoli · Thriller coreani · Horror giapponese | 4 | «Fast X e Outrage Beyond non sono spagnoli» |
| Josei · K-drama romantici | 5 | «minestrone BL/smut/shōjo» |

**Due bug verificati nel codice**:

1. `services/graph/strutturali.py`: `anime_sportivi` **non ha `anime=True`** (né `anime=False`):
   `ConcettoStrutturale("anime_sportivi", "Anime sportivi", "anime_sport", req_keywords_any={...})`
   → matcha qualunque film/serie di sport (Rocky Joe, Bull Durham, Major League).
2. **Le clausole di paese/lingua non vengono applicate nella conferma in testa**:
   `commedie_britanniche` ha `countries={"GB"}, forbid_countries={"US"}, languages={"en"}`,
   `drammi_francesi` ha `languages={"fr"}, forbid_countries={"US"}` — ma la conferma del nome guarda
   solo `req_genres_any` e passa con *Harry e Sally* (USA) e *Boogie Nights* / *Magnolia* (USA).

## Cosa fare

1. **`anime_sportivi`: aggiungere `anime=True`.** Verificare che nessun altro concetto di `X_struct`
   abbia un nome che afferma qualcosa che il predicato non chiede (esempi: nomi con «Anime» senza
   `anime=True`; «britanniche/francesi/spagnoli/coreani/giapponesi» senza `countries`/`languages`
   obbligatori; *Islam*, *Cristianesimo*, *Dei*, *Angeli*, *Capodanno* — etichette-religione o
   etichette-data che hanno prodotto Sbagliate: valutarne la rimozione o una clausola forte).
2. **La conferma del nome (`prova_del_nome`/`conferme_del_nome`/`valuta_predicato`) deve verificare
   TUTTE le clausole del concetto strutturale** su ogni titolo della testa: `anime` (True/False),
   `countries`, `forbid_countries`, `languages`, `forbid_languages`, `req_genres_any`,
   `forbid_genres`, `req_keywords_any`, `forbid_keywords`. Una clausola non soddisfatta = titolo
   `FALSE` (violazione hard). Il cancello `RIGA_TESTA_MIN = 4` conta solo i titoli che passano TUTTE
   le clausole.
3. **Niente allentamenti**: la correzione stringe, non allarga. Se una voce resta senza 4/5 titoli
   conformi, la riga muore (è il comportamento giusto).

## Accettazione

- **≥ 30 delle 37 righe SBAGLIATE** dei concetti citati (`Commedie britanniche`, `Drammi francesi`,
  `Anime sportivi`, `Thriller spagnoli`, `Thriller coreani`, `Horror giapponese`) **spariscono o
  cambiano nome/contenuto** nel nuovo dump.
- 0 righe con `Anime sportivi` che contengano titoli live-action; 0 righe con paese/lingua diverse
  da quelle dichiarate nel nome.
- `Purity@12` ≥ 99,5%; 0 duplicati; latenza ≤ 1.300 ms.
- `test_anime_sportivi_pretende_anime`, `test_commedie_britanniche_non_accetta_film_usa`,
  `test_tutte_le_clausole_del_concetto_sono_verificate_in_testa`.
- Il resto del giro 11 resta: le 28/29 sbagliate del giro 10 restano chiuse (nessun ritorno di
  *Autore contemporaneo*, *Classici d'autore*, *Halloween*, documentari in *Spazio*, stand-up in
  *Commedia nera*, horror in «leggeri»).

## File

`services/graph/strutturali.py` (concetti), `services/graph/tassonomia.py` (conferma/predicato),
`services/graph/interessi.py` (uso nella nomina).
