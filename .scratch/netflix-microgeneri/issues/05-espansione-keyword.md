# 05 — Espansione delle keyword col grafo (il meccanismo esiste già)

Status: needs-triage
Type: research

## Cosa ho trovato prima di scrivere codice

L'espansione per sinonimi **non va inventata**: esiste già ed è già misurata.

`src/data/sorelle-affini.json` (1.203 anchore) è generato da `scripts/build-sorelle-affini.js` partendo da `catalog.duckdb` **e** dal grafo gerarchico, con un criterio che è la risposta esatta al problema del grafo grezzo: una sorella del cluster L1 resta solo se **almeno il 15% dei suoi titoli ha anche l'ancora** e se i titoli in comune sono **≥3**.

Il commento nel build script lo dice già: `princess` + `enchant` condividono 4 titoli su 125 (3%) — ed è così che «tema principesse» restituiva Harry Potter. `mecha` + `gundam` ne condividono 56 su 58 (97%) e restano.

L'artefatto è consumato da `src/ricerca/risolutori.js` (`espandiConcetto`) per la ricerca «tema X». **Nessun catalogo lo usa.**

E fa già la scrematura giusta:

| ancora | sorelle proposte |
|---|---|
| `alien` | alien infection, alien abduction, extraterrestrial, ufo, aliens |
| `heist` | bank heist, heist gone wrong |
| `slasher` | slasher horror, proto-slasher |
| `vampire` | child vampire, bite, vampiress (female vampire) |
| `film noir` | **nessuna** (così `black and white` e `neo-noir` non entrano mai) |
| `mockumentary`, `dark comedy`, `giallo` | **nessuna** |

## L'effetto sui cataloghi, misurato

`data/expand_sweep.js` misura ogni preset: keyword attuali → sorelle dell'artefatto → conteggio e campione dopo. **34 cataloghi guadagnano ≥15 titoli**, ma l'omogeneità delle sorelle decide se il guadagno è qualità o rumore.

### Da fare — sorelle tutte pertinenti

| catalogo | ora | dopo | sorelle |
|---|---:|---:|---|
| Film di gangster | 354 | **594** | mafia, mafia boss, mob, mobster, mob boss, crime boss, irish mob, chinese mafia |
| Satira | 333 | **404** | satirical, media satire |
| Spionaggio & agenti segreti | 215 | **275** | american/russian/british/female spy, kgb, espionage, spy thriller |
| Tratti da libri (Film) | 1.611 | **1.693** | based on young adult novel, based on web novel, based on children's book |
| Film sulla boxe | 132 | **183** | boxer, boxing trainer |
| Spazio profondo & odissee cosmiche | 84 | **102** | outer space, space travel, space mission, nasa, space shuttle |
| Cacciatori di tesori & avventurieri | 73 | **96** | treasure, treasure hunter, excavation, archeology |
| Documentari: abissi & oceani | 70 | **86** | ocean, atlantic ocean, scuba diving, diver, diving |
| Biopic & storie vere | 240 | **255** | biographical, biographical drama, semi-biographical |
| Drammi romantici (Serie) | 283 | **349** | angst, psychological romance, gay romance, boys' love (bl) |

Campioni riletti dopo l'espansione: *Padrino I/II, Quei bravi ragazzi, City of God* · *Il grande dittatore, Stranamore* · *Kingsman, Intrigo internazionale, Le vite degli altri* · *Blackfish, The Cove*.

### Da NON fare — misurato, con il motivo

| catalogo | delta | perché |
|---|---:|---|
| Concerti e live | +440 | `live performance` / `concert` sono generici: in cima entra **Il pianista** |
| Storie sataniche | +144 | `possession` / `possessed` portano *Obsession 2026* e *La mummia 2026*. Si può riprovare col solo `exorcist` + `demonic possession` + `religious horror` |
| Apocalisse & sopravvivenza | +139 | `struggle for survival` / `fight for survival`: entra **Fight Club** |
| Sopravvivenza estrema | +107 | stesse sorelle |
| Horror atmosferico | +71 | `horror anthology`, `short compilation` |
| Drammi sportivi | +66 | `sport`, generico |
| Supereroi oscuri | +22 | `precure`, `magical girl`, `bloody fight` |
| Le grandi saghe | +18 | `battlestar galactica`, `electric shock` |
| Anime: dark & psicologico | +17 | `high fantasy` |

## Le due domande da decidere

1. **Dove vive l'espansione.** Congelata nel preset (`with_keywords` più lungo, deciso una volta e verificabile con `data/audit.js`) oppure a runtime dall'artefatto (`keywords_expand: true` in `buildPresetFromFilters`)? Il runtime rende il catalogo dipendente dalla versione dell'artefatto e non riproducibile; il congelamento no, ma va rifatto quando l'artefatto cambia (raro: versione 1, luglio).
2. **Chi ha l'ultima parola sulle sorelle.** L'artefatto propone; la lista finale va scritta a mano nel preset, con una nota su cosa è stato scartato e perché.

## Politica proposta (se si va avanti)

- L'espansione si applica **solo** dove tutte le sorelle sono pertinenti. Basta una parola generica (`sport`, `concert`, `killer`, `possession`, `black and white`) e il catalogo non si espande.
- Le sorelle scartate vanno scritte in un commento accanto al preset: fra sei mesi nessuno ricorda perché `possession` non c'è.
- Dopo l'applicazione: `data/audit.js` (convenzioni), `data/review.js --filter <id>` (campione), `npm test`.
