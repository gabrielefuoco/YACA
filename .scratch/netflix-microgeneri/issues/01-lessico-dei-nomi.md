# 01 — Lessico dei nomi dei cataloghi

Status: claimed
Type: task

Rendere i nomi coerenti con il registro deciso: **sentence case**, **medium solo nelle coppie** (suffisso su entrambi i membri), italiano salvo nomi propri, `Starring:` → `Con:`.

## Fatto

- **140 nomi rinominati** su 163 (`data/rinomina.js`, applicato da `data/apply_rinomina.js`). Restano identici solo i 4 che erano già a posto.
- Coppie allineate e suffissate su entrambi i membri: Mindfuck & colpi di scena, Whodunit & indagini, Neo-noir & detective oscuri, Viaggi nel tempo, Cyberpunk & distopia, Zombie & infezioni, Anime per bambini, Popolari, Nuove uscite, I più votati/Le più votate, Disney+, Prime Video, HBO & Max.
- Disambiguati i due preset che si chiamavano quasi uguale: `preset_pixar` «Pixar» e `preset_disney_animation` «Disney: classici animati».
- Tolti i medium falsi dai cataloghi singoli: «DC Comics (Film)» → «DC Comics», «Capolavori Anime (Film)» → «Capolavori anime», «Tratti da Videogiochi (Film)» → «Tratti da videogiochi».
- `Starring: X` (7) → `Con X`, coerente con `Regia: X`.
- Sostituiti i nomi che spiegavano il filtro invece del tema: «Feel-Good (Umore Leggero)» → «Buonumore», «Film Più Votati (All Time)» → «I più votati di sempre», «Storie d'Amore Drammatiche» → «Strappalacrime», «Storie di Sport & Riscatto» → «Drammi sportivi», «Squali & Mostri Giganti» → «Mostri & creature».

## Resta aperto

- **Le categorie (le pillole) sono ancora in Title Case** («🎬 Cinema d'Autore & Registi»): decisione rimandata a fine lavoro, perché sono stringhe replicate in `presets.js`, nei 5 file nuovi e in `ESPLORA_CATEGORIES`.
- `preset_piccolissimi` «Piccolissimi (0-3)»: la fascia d'età non è verificata sui dati. Va deciso se allargarla o toglierla.
- `preset_sad_romance` «Strappalacrime» (film) e `preset_romantic_drama_series` «Drammi romantici» (serie) raccontano quasi lo stesso tema: o si fa una coppia suffissata, o uno dei due cambia tema.

## Fatto quando

`node .scratch/netflix-microgeneri/data/audit.js` non segnala più Title Case residuo né coppie senza suffisso.

Nota: i test che parlano di «Film Popolari» costruiscono l'oggetto a mano e non leggono `getPresets()`, quindi la rinomina non li tocca.
