Status: open
Type: task

# 42 — G11-1: regole globali G1/G2/G3, fix `assi.py`, clausole CNF delle 16 voci recidive

## Perché (29 SBAGLIATE del giro 10, 5,0% — `sbagliate-g10.md`)

Tre cause in codice, verificate:
1. **Bug `assi.py`**: `_TONO_FESTE_E_VACANZE` dà a `christmas`/`christmas eve` ecc. tono «leggero»
   positivo, che **cancella** `horror` (cupo) → uno slasher natalizio passa il filtro «leggeri»
   («Storie di Natale · leggeri» con metà horror).
2. **Nessuna regola anti-documentario/stand-up**: *Spazio* = documentari IMAX, *Space opera* con un
   documentario, *Commedia nera* con uno stand-up, *Gravidanza* con uno stand-up, *Scozia*, *India*,
   *A24*.
3. **Voci vuote/stagionali/recidive** mai chiuse: *Autore contemporaneo* (6 righe: 3 S+3 V, dentro
   noir/thriller), *Classici d'autore* (9 righe: 1 S+8 V, tutti noir, duplica *Film noir*),
   *Halloween* (15 righe: 6 B/6 V/3 S), *Anime shōnen* (2 S+6 V: seinen cupi o commedia/parodia),
   *Lupi mannari*, *Zombie*, *Spazio*, *Space opera*, *Storie di Natale*, *Omosessualità maschile*,
   *Bisessuale · Convivere*, *Amore non corrisposto*, *Commedia romantica asiatica*, *Liceo
   giapponese*, *Animazione d'autore*, *Commedia nera*, *Thriller psicologico*, *Satira*.

## Cosa fare (codice di riferimento: `C:/Users/gabri/AppData/Local/Temp/yaca-full/risp3.txt` §1 e §4.1)

1. **Regola G1** — per ogni concetto che non dichiara `genre=99`: `forbid_genres |= {99, 10763,
   10764, 10767}` e `forbid_keywords |= {"stand-up comedy","stand-up","comedy special","concert",
   "live performance","making of","behind the scenes"}`.
2. **Regola G2** — la faccetta `leggeri` impone `forbid_genres |= {27, 53, 80}` e `forbid_adulto=True`
   (non solo `tono <= 0`).
3. **Regola G3** — `perche_hai_visto` (fallback) vietato se il profilo ha **≥15 semi** nel medium.
4. **Fix `assi.py`**: le keyword di festa non devono più cancellare un tono cupo (es. il contributo
   `christmas` non si somma se ci sono keyword `horror`/`slasher`/`killer`); test sul caso
   *Christmas slasher → tono non leggero*.
5. **Clausole CNF voce per voce** come nella tabella di `risp3.txt` §1: rimuovere dalla nomina
   *Autore contemporaneo* e *Classici d'autore*; vietare *Halloween* (fuori stagione) e *Spazio* e
   *Natale* nudi (broad); blacklist/broad bloccato per *Vite che cambiano*, *Solitudine*, *Crudeltà*;
   *Anime shōnen* → **Anime d'azione** (`anime=True`, `req_genres_any={10759,28}`, `forbid_genres={27}`,
   `forbid_keywords={seinen,shoujo,josei,slice of life,gag,parody,ecchi,harem,gore,vampire}`);
   *Lupi mannari* `signature={werewolf,lycanthrope}` + `req_genres_any={27,53}` + forbid wizard/magic
   school/zombie/vampire; *Zombie* `signature` + `forbid_genres={10751}` + forbid witch/demon/
   possession/anthology/comedy; *Space opera* `req_genres_any={878,10765}` + forbid 99/27 +
   signature; *Commedie natalizie* (req 35/10749/10751, forbid 27/53/80/99, forbid_adulto, signature);
   *Boys' Love (BL)* / *Storie gay* / *Storie lesbiche* al posto di *Omosessualità maschile*/**Bisessuale*
   (disattivare anche *Convivere*, *Amore non corrisposto*, *Amore psicologico*, *Cotte segrete*);
   *Commedia romantica asiatica* `anime=False`, forbid 16/27/53/80/9648/99, req_languages ko/ja/zh/th/tw,
   forbid ecchi/harem/hospital/doctor/medical drama; *Liceo giapponese* forbid sports/basketball/
   volleyball/…; nuovo **Anime sportivi**; *Animazione d'autore* `req_genres_any={16}` +
   `forbid_genres={10770,99}` + forbid christmas/santa claus/holiday/short film/tv special + prova solo
   via registi/studi d'autore; *Commedia nera* `req_genres_any={35}` + signature dark/black comedy;
   *Thriller psicologico* req 53/9648 + forbid 99/35/10751/16 + signature + forbid b movie/slasher/
   gore/monster; *Satira* req 35 + forbid 99/27/16 + signature social/political satire + forbid
   spoof/parody/slapstick/dystopia, e separare **Parodie**.

## Accettazione

- **≥ 23 delle 29 righe SBAGLIATE** di `sbagliate-g10.md` (coppie profilo+nome) sono **sparite o
  cambiate di nome/contenuto** nel nuovo dump.
- 0 titoli `genre 99` (Documentary) o `stand-up comedy` dentro righe di fiction; 0 horror in righe
  `leggeri`; 0 righe `Autore contemporaneo` / `Classici d'autore` / `Halloween` / fallback su profili
  ≥15 semi.
- `Purity@12` ≥ 99,5%; `test_storie_di_natale_leggere_non_accetta_horror`,
  `test_regola_g1_documentari_fuori_dalle_fiction`, `test_regola_g3_niente_fallback_sui_profili_caldi`.

## File

`services/graph/assi.py`, `services/graph/tassonomia.py`, `etichette_kw.py`, `interessi.py`,
`parametri.py`.
