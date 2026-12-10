# 02 — I 61 cataloghi nuovi (5 stream)

Status: claimed
Type: task

Cinque stream in parallelo, ognuno padrone di un file sotto `src/catalog/presets/`, tutti agganciati a `presets.js` con uno spread prima della traduzione in SQL. Brief condiviso: `brief.md`. Misure e campioni: `reports/`.

| stream | file | catalogo | categoria (pillola) |
|---|---|---|---|
| A | `mondo.js` | 13 | 🌍 Cinema dal Mondo |
| B | `stagioni.js` | 8 | 🎄 Natale & Halloween |
| C | `classici.js` | 13 | 🕰️ Classici Eterni · 📚 Tratti da Libri |
| D | `identita.js` | 10 | 🏳️🌈 LGBTQ+ · 💕 Romantico · 🙏 Fede & Spiritualità |
| E | `genere.js` | 16 | categorie esistenti (commedie, crime, sci-fi, horror, anime) |

Nessuno è attivo di default: entrano in Esplora spenti, come chiesto. Il manifest di chi si iscrive non cambia.

## Cosa ha prodotto il giro di revisione

Il primo giro non è passato in blocco. Correzioni chieste e ottenute:

- **`preset_halloween_movies` eliminato** (B): senza un genere, la keyword `halloween` collassava sulla top di `preset_halloween_horror` (Psyco, La cosa, L'esorcista identici).
- **`preset_christmas_kids` → `preset_christmas_family`** «Natale in famiglia» (B): la fascia «per i più piccoli» apriva con *La vita è meravigliosa* e *Mamma, ho perso l'aereo*. Un'etichetta d'età che promette una cosa e ne mostra un'altra è un danno, non un catalogo.
- **`preset_lgbtq_comedy` stretto** (D): da 161 a 124, perché apriva con *Green Book*, *Billy Elliot* e *Pomodori verdi fritti*. Ora 14/15 del campione sono commedie queer.
- **`preset_anime_comedy` / `preset_anime_drama` resi disgiunti** (E), che si aprivano con gli stessi cinque titoli.
- **`preset_teen_horror` ripulito** (E) dalla guerra e dal crime che entravano dalla keyword «teenager».
- **`preset_anime_horror` non fatto**: genere TV 16 + keyword non regge, e le unioni di keyword pescavano harem e sport.

## Debito noto che resta (non risolto qui)

- `preset_teen_drama` «Teen drama & coming of age» e `preset_teen_drama_comedy` «High school & teen drama» sono due cataloghi quasi sovrapposti, entrambi preesistenti.
- `preset_hbo` «Produzione HBO» (serie) e `preset_hbo_max_series` «HBO & Max (Serie)» si sovrappongono largamente.
- `preset_football_movies`: 131 titoli, ma *I miserabili* (Ladj Ly) resta dentro dalla keyword `football (soccer)`.
- `preset_faith_spirituality`: *La società della neve* non è cinema religioso; il resto del campione regge.

## Fatto quando

`node .scratch/netflix-microgeneri/data/audit.js` non segnala nulla sui cataloghi con categoria nuova, `npm test` passa, e ogni catalogo appare nella sua pillola di Esplora.
