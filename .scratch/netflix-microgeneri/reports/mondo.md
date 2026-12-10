# Report — A · `src/catalog/presets/mondo.js` (categoria 🌍 Cinema dal Mondo)

Strumento: `node .scratch/netflix-microgeneri/data/try.js` (parquet in memoria). Ogni totale qui sotto è
stato **rimisurato sul blocco `queries` esatto** scritto nel file (`try.js --json '<queries[0]>'`), non su
una variante a mano. Tipo: `movie` per tutte le voci (nessun gemello serie ha superato la soglia in modo
utile senza duplicare i preset esistenti: vedi «Temi scartati»).

Difficoltà comune a tutti i cataloghi nazionali: `production_countries` in TMDB elenca **tutte** le
coproduzioni, quindi senza esclusioni mezzo cinema USA risulta britannico, canadese o spagnolo. Ogni voce
quindi toglie gli USA (`without_origin_country: 'US'`) e, dove la lingua è discriminante, aggiunge
`with_original_language`.

## Cinema britannico — `preset_cinema_british` (movie)
Filtro: `with_origin_country GB`, `with_original_language en`, `without_origin_country US`, `vote_count>=100`
Totale: **1.310**
Campione: Il pianista 2002 · The Lobster 2015 · Moonraker 1979 · Talk to Me 2023 · L'ultimo imperatore 1987 ·
28 giorni dopo 2002 · GoldenEye 1995 · Lawrence d'Arabia 1962 · Love Actually 2003
Scartati: solo GB `vote_count>=50` → 2.350 ma in testa *Interstellar*, *Oppenheimer*, *The Imitation Game*
(coproduzioni USA); solo GB senza esclusione US → 4.275, dominato da Hollywood. GB + `lang en` senza
esclusione US → 2.147: ancora *Oppenheimer* in testa. `vote_count>=200` → 839 (troppo tagliato per un
catalogo «importante»).
Note: *L'ultimo imperatore* resta: coproduzione GB/IT/CN reale. Senza il filtro di lingua entrano
*Sentimental Value* (NO) e *Pinocchio: Unstrung*; con `lang en` il campione torna coerente.

## Cinema spagnolo — `preset_cinema_spagnolo` (movie)
Filtro: `with_origin_country ES`, `with_original_language es`, `without_origin_country US`, `vote_count>=100`
Totale: **414**
Campione: Madres paralelas 2021 · Tesis 1996 · Contrattempo 2017 · Storie pazzesche 2014 · La pelle che abito 2011 ·
Tre passi sopra il cielo 2010 · [•REC]⁴ 2014 · Il buco - Capitolo 2 2024
Scartati: ES senza esclusione US → 968 ma con *Klaus*, *Per qualche dollaro in più* (spaghetti western IT/ES,
legittimo ma fuori tema) e titoli US-Spain; ES + `without US` senza filtro di lingua → 968 (il campione
include produzioni in inglese girate in Spagna); ES + `lang es` + `without US` senza soglia alta → 678 con
parecchio cinema direct-to-video a 50 voti; `vote_count>=200` → 329.
Note: il preset esistente `preset_spanish_thriller` è ristretto al genere Thriller, quindi non c'è duplicazione.

## Cinema nordico — `preset_cinema_nordico` (movie)
Filtro: `with_origin_country SE|NO|DK|FI|IS`, `without_origin_country US`, `vote_count>=50`
Totale: **730**
Campione: Sentimental Value 2025 · Sisu 2025 · The Ugly Stepsister 2025 · Il posto delle fragole 1957 ·
Dancer in the Dark 2000 · Il settimo sigillo 1957 · Dogville 2003 · La persona peggiore del mondo 2021 ·
Queen of Hearts 2019
Scartati: `vote_count>=200` → 241 (troppo pochi). Senza esclusione US il campione si riempie di
produzioni USA girate in Scandinavia.
Note: *Dogville* e *Dancer in the Dark* sono DK reali; *9th Company* (RU/FI) è coproduzione e resta.
`preset_nordic_noir` è serie + crime: nessun conflitto.

## Cinema est-europeo — `preset_cinema_est_europeo` (movie)
Filtro: `with_origin_country PL|CZ|HU|RO`, `with_original_language pl|cs|hu|ro`, `without_origin_country US`, `vote_count>=50`
Totale: **314**
Campione: 365 giorni 2020 · Cold War 2018 · Il figlio di Saul 2015 · Corpus Christi 2019 · Seksmisja 1984 ·
Corpo e anima 2017 · The Painted Bird 2019 · I colori del male: Rosso 2024
Scartati: PL|CZ|HU|RO + `without US` **senza** filtro di lingua → 489, ma in testa *The Ugly Stepsister*
(NO/PL), *La signora Harris va a Parigi* (UK/PL), *Loving Vincent* (PL/UK): coproduzioni occidentali.
Soglia 100 voti → 147 (sotto i 150); tenuta la soglia 50 per non svuotare il catalogo.
Note: il campione è dominato dalla Polonia (365 giorni, Furioza) perché è il mercato con più voti TMDB;
Ungheria/Cechia/Romania sono presenti ma più in basso. *Il pianista* (coproduzione PL/FR/GB/DE) esce dal
filtro perché la sua lingua originale è `en`: è il taglio giusto, è un film inglese girato in Polonia.

## Cinema russo e sovietico — `preset_cinema_russo` (movie)
Filtro: `with_origin_country RU|SU`, `with_original_language ru`, `without_origin_country US`, `vote_count>=50`
Totale: **456**
Campione: Va' e vedi 1985 · Stalker 1979 · Andrej Rublëv 1966 · Il maestro e Margherita 2024 · 9th Company 2005 ·
Chernobyl 1986 2021 · 12 ore per la fine del mondo 2022 · Lezioni di persiano 2020
Scartati: RU|SU + `without US` senza lingua → 500 con *Iron Mask* (RU/CN) e titoli doppiati; `vote_count>=100` → 203
(buono ma sottile). Il codice `SU` è quello che TMDB usa per l'URSS: senza di esso tutto il catalogo
sovietico sparirebbe.
Note: restano alcuni titoli di cassetta russi con pochi voti (*Naughty Girl*, *Titanium*): il pubblico del
catalogo li trova comunque in coda, non in testa.

## Cinema giapponese — `preset_cinema_giapponese` (movie)
Filtro: `with_original_language ja`, `without_genres 16`, `without_keywords 210024`, `vote_count>=100`
Totale: **414**
Campione: Perfect Days 2023 · Godzilla Minus One 2023 · Ran 1985 · Vivere 1952 · I sette samurai 1954 ·
Harakiri 1962 · Anatomia di un rapimento 1963 · Un affare di famiglia 2018 · Kagemusha 1980
Scartati: `lang ja` senza esclusione animazione → 1.465, ma è per due terzi lo stesso materiale di
`preset_anime_movies_top` / `preset_ghibli`; `country JP` + `without US` → 1.524 e ci finiscono
*Monster Hunter* e *Silent Hill*; `country JP` + `without US` + no-animazione → 457, con gli stessi intrusi.
Con `lang ja` + no-animazione a 50 voti → 749, ma il campione si riempie di direct-to-video.
Note: la scelta di `with_original_language` invece del paese è deliberata (il Giappone coproduce molto).

## Cinema cinese — `preset_cinema_cinese` (movie)
Filtro: `with_origin_country CN`, `without_origin_country US|HK`, `without_original_language en`, `without_genres 16`, `without_keywords 210024`, `vote_count>=50`
Totale: **234**
Campione: A Place Called Silence 2024 · Blades of the Guardians 2026 · Big World 2024 · Still Life 2006 ·
The Wandering Earth - L'inizio 2023 · Creation of the Gods I 2023 · Tigri all'assalto 2016
Scartati: CN|HK|TW + `without US` → 882 con *Miraculous* e *Monster Hunter*; CN|HK|TW + `without US` +
`not lang en` + no-animazione → 820; CN da sola + `without US` + no-animazione → 456 ma in testa
*Monster Hunter* e *The Transporter Legacy* (produzione in lingua inglese), da cui il filtro `not lang en`.
HK escluso dalla Cina per non duplicare il catalogo di Hong Kong qui sotto.
Note: `without_origin_country HK` rende i due cataloghi quasi disgiunti; i rari titoli CN+HK
(*Hero*) restano in entrambi, è corretto.

## Cinema di Hong Kong — `preset_cinema_hong_kong` (movie)
Filtro: `with_origin_country HK`, `without_origin_country US`, `without_original_language en`, `without_genres 16`, `without_keywords 210024`, `vote_count>=50`
Totale: **523**
Campione: The Shadow's Edge 2025 · Shaolin Soccer 2001 · Kung Fusion 2004 · Addio mia concubina 1993 ·
In the Mood for Love 2000 · Hong Kong Express 1994 · Drunken Master 1978 · Dalla Cina con furore 1972 ·
Angeli perduti 1995
Scartati: HK + `lang zh` → 446 (perde tutto il cinema cantonese, che in TMDB è `cn`, non `zh`);
HK senza `not lang en` → 535 con *The Witch: Part 1* (KR/HK) e produzioni anglofone.
Note: `without_genres 16` tiene fuori l'animazione HK, che appartiene ai cataloghi anime.
`preset_asian_action` copre solo l'azione JP/KR/HK: qui il perimetro è più largo, non identico.

## Cinema indiano regionale — `preset_cinema_indiano_regionale` (movie)
Filtro: `with_origin_country IN`, `with_original_language ta|te|ml|bn|kn|mr|pa|gu`, `vote_count>=50`
Totale: **247**
Campione: RRR 2022 · Baahubali 2 2017 · Bahubali: The Beginning 2015 · K.G.F: Chapter 1 2018 ·
Kalki 2898-AD 2024 · Maharaja 2024 · Jailer 2023 · Devara Part 1 2024 · All We Imagine as Light 2024
Scartati: nessun filtro di lingua (IN + 50 voti) → troppo ampio e sovrapposto a `preset_bollywood`
(`lang hi` + `IN`); hindi escluso per costruzione, così i due cataloghi sono disgiunti.
Note: nome «regionale» e non «del Sud» perché dentro ci sono anche bengalese, marathi e punjabi.
Il campione è pieno di titoli in telugu/tamil/kannada con titolo non latinizzato: è corretto, sono
i film che il pubblico indiano cerca, ma la resa italiana del titolo spesso non esiste.

## Cinema mediorientale — `preset_cinema_mediorientale` (movie)
Filtro: `with_origin_country EG|SA|AE|LB|IL|IR|TR`, `with_original_language ar|he|fa|tr`, `without_origin_country US`, `vote_count>=50`
Totale: **392**
Campione: Una separazione 2011 · Il regno d'inverno 2014 · Il sapore della ciliegia 1997 · Taxi Teheran 2015 ·
About Elly 2009 · La bicicletta verde 2012 · Caramel 2007 · Dov'è la casa del mio amico? 1987 ·
Miracle in Cell No. 7 2019 (TR)
Scartati: EG|SA|AE|LB|IL|IR|TR + `without US` senza lingua → 457, con *Sentimental Value* (NO), *La chimera*
(IT/FR/CH) e *The Ledge*; sole Egitto/Golfo/Levante/Iran (`without TR`) → 116, sotto soglia.
Note: il campione è trascinato dalle commedie turche di cassetta (*Recep İvedik 7*, *Sağ Salim*):
il filtro di lingua non le toglie, sono legittimamente mediorientali. Il cinema turco «d'autore» resta
in fondo alla lista.

## Cinema latinoamericano — `preset_cinema_latinoamericano` (movie)
Filtro: `with_origin_country MX|AR|BR|CO|CL`, `with_original_language es|pt`, `without_origin_country US`, `vote_count>=50`
Totale: **957**
Campione: City of God 2002 · Amores perros 2000 · Storie pazzesche 2014 · Il contrattacco 2025 ·
Socias por accidente 2026 · Io sono Frankelda 2025 · Elize 2026 · I vantaggi del tradimento 2023
Scartati: MX|AR|BR|CO|CL + `without US` senza lingua → 1.030 con *Cannibal Holocaust* (IT/CO) e
*Rosebush Pruning*; `vote_count>=200` → 214.
Note: il grosso del volume è messicano e brasiliano; Argentina/Cile/Colombia sono presenti soprattutto
nel cinema d'autore (che però ha pochi voti e quindi sta in coda).

## Cinema canadese — `preset_cinema_canadese` (movie)
Filtro: `with_origin_country CA`, `without_origin_country US`, `vote_count>=100`
Totale: **488**
Campione: Il piccolo principe 2015 · Ballerina 2016 · Resident Evil 2002 · È solo la fine del mondo 2016 ·
Below Her Mouth 2017 · Red Rooms 2023 · Silent Hill 2006 · La donna che canta 2010 · Martyrs 2008
Scartati: CA + `without US` a 50 voti → 909 (in testa *Rosebush Pruning*, *Night of the Zoopocalypse*,
*Quel nostro piccolo segreto*: direct-to-video); CA senza esclusione US → migliaia di titoli Hollywood
girati a Toronto/Vancouver.
Note: il «canadese» vero nel campione è il Québec (*Il piccolo principe*, *Ballerina*, *È solo la fine del
mondo*, *Red Rooms*); *Resident Evil* e *Silent Hill* sono coproduzioni CA/FR/JP legittime.

## Cinema australiano — `preset_cinema_australiano` (movie)
Filtro: `with_origin_country AU`, `without_origin_country US`, `vote_count>=100`
Totale: **217**
Campione: Talk to Me 2023 · Interceptor 1979 · Interceptor - Il guerriero della strada 1981 · Babadook 2014 ·
Predestination 2014 · One Life 2023 · Diario di una lumaca 2024 · Triangle 2009 · Mad Max - Oltre la sfera
del tuono 1985 · Mary and Max 2009 · Mr. Crocodile Dundee 1986
Scartati: AU + `without US` a 50 voti → 354; `vote_count>=200` → 120 (sotto soglia).
Note: l'Australia è il caso più pulito: il campione è al 100% cinema australiano (Mad Max, Babadook,
Predestination). *One Life* è coproduzione GB/AU.

---

## Temi scartati (con la misura)

| Tema | Filtro provato | Totale | Perché è fuori |
|---|---|---|---|
| Taiwan | `country TW`, `without US`, 50 voti | 108 | Sotto la soglia 150; fuso con la Cina avrebbe riportato *Miraculous* e *Monster Hunter*. Il cinema taiwanese resta scoperto: segnalato, non forzato. |
| Africa (ZA/NG/MA/KE/SN/GH/TN/DZ) | `without US`, 50 voti | 142 | Sotto soglia e campione sporco: *Death Race 2*, *Mia e il leone bianco*, *Il mio amico in fondo al mare* sono produzioni sudafricane di servizio, non cinema africano. |
| Sud-est asiatico (TH/VN/ID/PH/MY/SG) | `without US`, 50 voti | 196 | Campione inaffidabile (code-share USA/TH, *L'amante* FR/VN). Con il filtro di lingua (th|vi|id|fil|ms) → 110, sotto soglia. |
| Cinema tedesco | non misurato in dettaglio | — | Non era nella lista della sezione A; oggi YACA ha solo `preset_german_dark` (serie). Buco noto, lasciato a chi coordina. |
| Gemelli serie (spagnole, giapponesi live-action, latinoamericane) | `--type series`, 20 voti | ES 275 · JP 214 · LATAM 773 | Passano la soglia dei 150 ma creano una coppia film/serie che obbligherebbe al suffisso su **entrambi** i nomi («Cinema spagnolo (Film)» / «Cinema spagnolo (Serie)»). Ho tenuto il catalogo di sola film per non sporcare i nomi: se si vogliono, i tre numeri sono già misurati e pronti. |
