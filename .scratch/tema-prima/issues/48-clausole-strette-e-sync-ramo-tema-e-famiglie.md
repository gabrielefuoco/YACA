Status: open
Type: task
Blocked-by: 47

# 48 — G13-2: clausole strette (BL, Doc sportivi, Fantasmi, Clown, Commedie natalizie), sync sul ramo `tema`, famiglie anti-doppioni

## Perché

Tolte le 7 «Commedie britanniche» (ticket 47), le altre 13 sbagliate del giro 12 cadono in tre cause
(`risp4.txt` §1.3): clausole troppo larghe su 4 voci, doppioni/buchi del ramo `tema` non coperti
dalle patch g11, famiglie semantiche incomplete nel gate anti-doppioni.

## Cosa fare (`risp4.txt` §1.3, §3.3)

1. **Clausole strette**:
   - `boys_love`: `languages={"ja","th","ko","zh","tw","vi","ph"}` (chiude P37 S + 7 V di cinema queer
     occidentale).
   - `documentari_sportivi` (se esiste come voce di tassonomia/CNF): firma solo keyword sportive pure,
     `forbid_keywords={"filmmaking","film director","cinema","actor","actress","biography","music"}`
     (chiude P39 S: *Spielberg*, *Val*, *STILL*).
   - `Fantasmi` (voce CNF): `forbid_keywords={"christmas","christmas eve","scrooge","charles dickens","holiday"}`
     (chiude P02 S: 8 versioni del *Canto di Natale*).
   - `Clown`: togliere `circus`/`carnival`, tenere solo la firma `{"clown","killer clown","evil clown"}`
     + `req_genres_any={27,53}` (chiude P05 S).
   - `commedie_natalizie`: `req_genres_all={35}` (Comedy obbligatorio) invece di
     `req_genres_any={35,10749,10751}` + `forbid_genres={16,27,53,80,18,10770}`.
2. **Sync delle patch g11 sul ramo `tema`** (dove oggi non vengono applicate):
   - disattivare dal ramo `tema` (`ETICHETTE_KW`/`VOCI_DISATTIVATE`): `Anime · Dal manga`,
     `Dal manga`, `Shōnen`, `Shōnen · leggeri`, `Seinen`, `Seinen · leggeri`, `Shōjo`, `Nazismo`,
     `Occupazione nazista` (già coperti da tassonomia / *Film di guerra*);
   - `Zombie`: `forbid_genres={35}`; `Commedia satirica`: `forbid_keywords={"spoof","parody","slapstick comedy"}`
     — applicate **anche** quando la riga esce dal ramo `tema` o dalla voce sorella;
   - vietare le faccette `leggeri`/`cupi` su etichette demografiche e su `Stop-motion`.
3. **`FAMIGLIE_SEMANTICHE`** (`risp4.txt` §3.3 `FAMIGLIE_G13_EXTRA`): chiudere i doppioni
   `Erotico`/`Erotismo`, `Amore gay`/`Cuori infranti`, `Storie lesbiche`/`Relazioni lesbiche`/
   `Girls' love`/`Storie LGBTQ+`/`Coming out`/`Boys' Love`, `Isekai`/`Mondo fantastico`/`Avventura · Mondo fantastico`,
   `Parodie e spoof`/`Demenziale · Parodia`, `Dramma d'epoca`/`Dramma in costume`.

## Accettazione

- 0 titoli non asiatici in *Boys' Love (BL)*; 0 righe `Anime · Dal manga`, `Shōnen · leggeri`,
  `Nazismo`; 0 duplicati nelle famiglie citate (gate automatico sul dump).
- ≥ 11 delle 13 sbagliate singole di `sbagliate-g12.md` sparite/ripulite (restano fuori solo quelle
  che il ticket 47 già chiude).
- Le 28/29 sbagliate del giro 10 restano chiuse; nessuna riga buona del giro 12 persa senza motivo
  dichiarato (elenca le sparite con il loro verdetto del giro 12).
- Determinismo ok, latenza ≤ 1.300 ms, suite verde (+1 rosso preesistente), test nuovi per ogni
  clausola aggiunta (uno per voce, con un esempio positivo e uno negativo reale dal canone).

## File

`services/graph/strutturali.py`, `services/graph/clausole_g11.py`, `services/graph/tassonomia.py`,
`services/graph/etichette_kw.py`, `services/graph/interessi.py`, `services/graph/tests/`.
