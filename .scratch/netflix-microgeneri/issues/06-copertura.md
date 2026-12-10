# 06 — Copertura: chi resta fuori dai cataloghi

Status: needs-triage
Type: research

Report rigenerabile: `data/coverage.js --write` → `reports/coverage.md`. Universo: 49.098 titoli (film ≥50 voti, serie ≥20).

**Aggiornamento dopo le 5 mosse** (soglia incasso su *Campioni d'incasso*, anime popolari a 50 voti, anime occidentale, serie da videogiochi, film sulla musica, soap): 224 cataloghi misurati su 225,

| | titoli | quota |
|---|---:|---:|
| in almeno un catalogo | 40.548 | 82,6% |
| entro la posizione 200 | 17.843 | 36,3% |
| in nessun catalogo | 8.550 | 17,4% |

La copertura è **scesa** dal 92,6% al 82,6% perché il 92,6% era finto: lo produceva *Campioni d'incasso* con 64.527 film dentro. Non abbiamo perso niente, abbiamo smesso di contare un dump come catalogo.

## Il numero che inganna

| | titoli | quota |
|---|---:|---:|
| in almeno un catalogo | 45.442 | 92,6% |
| in almeno un catalogo, entro la posizione 200 | 17.629 | 35,9% |
| in nessun catalogo | 3.656 | 7,4% |
| **in nessun catalogo, tolti i cataloghi «aperti»** | **9.397** | **19,1%** |

`preset_blockbusters` contiene **64.527 film**: il 66% dell'intera tabella film. Non seleziona, ordina — `revenue.desc` senza soglia d'incasso — quindi qualunque film sopra i 20 voti è «dentro un catalogo» per costruzione. È l'unico catalogo sopra metà del dump, e da solo sposta la copertura dal 19,1% al 7,4%.

## Chi tappa le prime 200 posizioni

La stessa dozzina di classici sta nella testa di quasi ogni riga, perché quasi ogni catalogo ordina per qualità o popolarità sullo stesso bacino:

`La cosa` in 13 top-200 · `Shrek` 12 · `Interstellar`, `Inception`, `Matrix`, `Alien`, `Blade Runner`, `Il ritorno dei morti viventi` 11 · `Il cavaliere oscuro`, `Schindler's List`, `Shining`, `Mademoiselle` 10.

Non è un errore, è la conseguenza di avere 221 cataloghi che pescano dallo stesso ordinamento. Se un catalogo deve distinguersi, l'ordinamento (o il pavimento di voti) deve cambiare, non il filtro.

## I filoni che restano fuori

Profilo dei 9.397 orfani (keyword più frequenti):

| filone | segnale | stato |
|---|---|---|
| **Anime** | `anime` 845, `based on manga` 380, `shounen` 119, `slice of life` 195, `seinen` 91, `ecchi` 104, `harem` 73, `mecha` 51 | i cataloghi anime chiedono `original_language = ja` **e** una keyword di sottogenere. 825 orfani sono anime mappati Kitsu: sotto i 100 voti (`preset_pop_anime` parte da lì) o non giapponesi |
| **Anime occidentale** | 61 serie + 42 film in `anime_mappings` con lingua ≠ `ja` | *Cyberpunk: Edgerunners* (8.5, 2.016 voti) è il primo orfano per qualità: Netflix lo dà `en`, quindi nessun catalogo anime lo prende e i cataloghi serie lo escludono per la keyword anime |
| **Musica dal vivo** | 1.178 film con genere Musica fuori da `preset_concerts_live` | quel catalogo usa solo `concert film` (163 titoli): *Metallica S&M*, *MJ HIStory*, *Linkin Park Live in Texas*, *Shakira El Dorado* restano fuori |
| **Serie tratte da videogiochi** | 123 serie con `based on video game` | esiste solo `preset_videogame_movies` |
| **Romance** | `romance` 335, `romcom` 56 | coperti solo i film con genere Romance; le serie romantiche sono una sola |
| **Sitcom / workplace comedy** | 205 + 47 | `preset_sitcoms` chiede `vote_count ≥ 50` e tre keyword |
| **Telenovela, game show** | 61 + 44 | nessun catalogo |

## Cosa proporrei, in ordine di rapporto valore/costo

1. **Soglia su `preset_blockbusters`** (`revenue >= 1` o `> 1M`): smette di essere «tutto il dump ordinato» e diventa un catalogo. Cambia anche tutte le misure di copertura.
2. **`preset_anime_west`**: `anime_mappings` AND `original_language != 'ja'` — 61 serie + 42 film, e prende il miglior orfano d'Italia.
3. **`preset_videogame_series`** (123) — il gemello che manca.
4. **Abbassare `preset_pop_anime` a 50 voti** oppure aggiungere «Anime recenti»: è l'unico modo per prendere gli 825 anime orfani senza inventare sottogeneri.
5. **Allargare `preset_concerts_live`** a `genre 10402 AND NOT musical` (+1.178 candidati, da scremare) o aggiungere «Film sulla musica».
