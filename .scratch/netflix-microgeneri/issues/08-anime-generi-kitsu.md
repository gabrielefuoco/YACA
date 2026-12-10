# 08 — Generi Kitsu mappati su TMDB: 11 scaffali anime nuovi

Status: claimed
Type: task

Lavoro fatto da uno slave `agy` su input preciso: scaricare la tassonomia di Kitsu (`/api/edge/genres`, 62 generi), mapparla sulle keyword TMDB con include **ed exclude motivati**, misurare ogni scaffale sul motore vero. Artefatti: `data/kitsu-genres.json`, `data/kitsu-mapping.json`, `reports/kitsu-generi.md`.

## Come è andata la mappatura

62 generi su 62 trattati. **9 rifiutati con motivo** perché in TMDB non hanno un equivalente onesto:

| Kitsu | perché non si mappa |
|---|---|
| School, Kids, Mature, Youth | contenitori demografici, non generi: `school` da sola prende 123 serie anime e 0 pertinenza |
| Documentary, Friendship | zero/troppo trasversali: `friendship` è in quasi tutti gli shonen |
| Doujinshi, Mahou Shounen | nessuna keyword TMDB corrispondente |
| Anime Influenced | per definizione è animazione **non** giapponese in stile anime (Castlevania) |

**13 verdetto `shelf`**, gli altri 40 `skip` o `duplicate` di un preset esistente (Action, Adventure, Comedy, Drama, Sports, Slice of Life, Psychological, Martial Arts, Super Power, Mecha, Isekai, Kids): la tassonomia di Kitsu conferma che buona parte dei sottogeneri anime ce l'avevamo già.

## Le 11 che ho creato (dopo il secondo giro di campioni)

| scaffale | Kitsu | titoli | campione |
|---|---|---:|---|
| Anime: fantascienza | Sci-Fi | **181** | DBZ, Code Geass, A Certain Magical Index, SAO, Digimon |
| Anime: soprannaturale | Supernatural | **277** | Bleach, Jujutsu Kaisen, JoJo, FMA Brotherhood, Monogatari |
| Anime: fantasy & magia | Fantasy + Magic | **181** | Naruto, Pokémon, DBZ, Hunter x Hunter, Frieren, One Piece |
| Anime: romantici | Romance | **311** | Chihayafuru, Sailor Moon, Ancient Magus' Bride, Tokyo Revengers |
| Anime: ecchi & harem | Ecchi + Harem | **320** | Mushoku Tensei, Ranma ½, High School D×D, Rent-a-Girlfriend |

Tre decisioni prese **contro** la mappatura proposta, dopo aver misurato:

1. **Demoni eliminato**: 91 titoli, ma l'85% (77) stava già dentro «soprannaturale».
2. **Fantasy e magia uniti**: condividevano 74 titoli su ~190, ed erano due scaffali con le stesse prime righe.
3. **Fantasy reso disgiunto da Soprannaturale**: restavano 131 titoli in comune su 277 e la testa delle due righe era identica (Bleach, JJK, JoJo). Le keyword del soprannaturale (fantasmi, yōkai, demoni, vampiri, spiriti) sono ora in `without_keywords` del fantasy: 312 → **181**, sovrapposizione zero, e il fantasy tiene Naruto/Pokémon/Frieren.
4. **Ecchi e harem uniti**: 102 titoli in comune su 183.


## Secondo giro: le correzioni chieste sui campioni

Il primo giro aveva scaffali troppo larghi. Cosa è stato tolto, e perché:

| scaffale | prima | ora | correzione |
|---|---:|---:|---|
| Anime: fantascienza | 181 | **145** | fuori le keyword che facevano entrare i battle shonen: `cyborg`/`android` (Dragon Ball Z), `future`/`futuristic` (A Certain Magical Index, Aria), `artificial intelligence` (Sword Art Online, Digimon), il `space` nudo (Dragon Ball Super). Campione: Code Geass, Cowboy Bebop, Evangelion, Gundam, Eureka Seven |
| Anime: magia (era «fantasy & magia») | 312 | **204** | fuori tutte le keyword del fantasy (`fantasy`, `fantasy world`, `high fantasy`, `dark fantasy`, `urban fantasy`, `sword and sorcery`): con quelle il campione era Naruto/Pokémon/One Piece. Restano `magic`, `magic school`, `witch`, `wizard`, `magical girl`, `magical object/creature` → Frieren, Sailor Moon, Ancient Magus' Bride, Black Clover |
| Anime: soprannaturale | 277 | **144** | fuori `supernatural`, `supernatural power`, `supernatural ability`: ce li ha ogni shonen, ed erano loro a portare Bleach/Index/FMA. Restano yōkai, fantasmi, vampiri, spiriti, demoni (meno isekai e reincarnazione) → JJK, Monogatari, Natsume, Blue Exorcist, InuYasha, Mushishi |
| Anime: romantici | 311 | **313**, ∩ shōjo **0** | lo shōjo (keyword 206437) è ora escluso: 55 titoli, e il 75% stava dentro «romantici». Non è più lo stesso scaffale |

## Le 6 aggiunte

| scaffale | titoli | campione |
|---|---:|---|
| Anime: mistero | **68** | Il monologo della Speziale, Detective Conan, Lupin III, Death Note, Bungou Stray Dogs |
| Anime: storico | **73** | Il monologo della Speziale, Nintama Rantarou, Rurouni Kenshin, Golden Kamuy, Hell's Paradise |
| Anime: militare | **65** | FMA Brotherhood, L'attacco dei giganti, Code Geass, Kaiju No. 8, Saga of Tanya |
| Anime: giochi | **62** | Chihayafuru, Yu-Gi-Oh (5 serie), Duel Masters, SAO, Overlord, Beyblade |
| Anime: parodia | **64** | Osomatsu-san, Dr. Slump, Konosuba, One-Punch Man, Sakai K, MASHLE |
| Anime: horror | **74** | Tokyo Ghoul, Death Note, Dorohedoro, Kiseiju, Higurashi, Berserk |

Due note oneste: «giochi» è molto Yu-Gi-Oh (5 serie su 8 in testa), e «militare» prende le storie di stato militare più che i film di guerra (FMA, AoT). Sono comunque scaffali coerenti.

Trappola trovata rigenerando i blocchi: la prima versione di «ecchi & harem» era scesa a **81** perché il blocco escludeva la keyword `ecchi` fra le «escluse comuni». Corretto: 309.

## Terzo giro: decenni, studi, e le due nicchie che valevano

Aggiunti 17 scaffali (251 → 254 dopo le correzioni, 3 in più del previsto):

**Decenni mancanti** — avevamo solo '80/'90 e 2000: Anime anni 2010 **737**, Anime anni 2020 **662**, Film anime anni 2010 **282**, Film anime anni 2020 **123**.

**Studi** — è l'asse che per gli anime vale quanto «Regia:» per i film. Madhouse **83**, Bones **39**, MAPPA **38**, WIT Studio **22**, Kyoto Animation **21**, Shaft **20**, Trigger **12**, ufotable **7**. Restano nella pillola 🏮 Solo Anime: una pillola dedicata richiede una modifica al frontend, perché lo split Film anime/Serie anime guarda `tipo === 'anime'` prima della categoria.

**Nicchie** — Anime: mahou shoujo **62** (Sailor Moon, Magica Doremì, Cardcaptor Sakura, Nanoha), Anime: idol & musica **65** (Euphonium, Blue Orchestra, Aikatsu, Oshi no Ko, Bugie d'aprile).

**Samurai** **34** con le keyword pulite (`samurai`, `ronin`, `shogun`): Rurouni Kenshin, Dororo, Samurai Champloo, Gintama, The Elusive Samurai. «katana» e i periodi storici sono fuori: portavano Bleach e InuYasha, e i periodi sono già in «Anime: storico».

**Lacrime** — qui le keyword non esistono come segnale: in TMDB anime `tragedy` sta su Jujutsu Kaisen e L'attacco dei giganti, `terminal illness` su **un** titolo, `grief` su due. Quindi è una **lista curata a mano** (`ids` espliciti, non una query): 11 serie (Clannad, Violet Evergarden, Banana Fish, Nana, Fruits Basket, Angel Beats!, Plastic Memories, Tokyo Magnitude 8.0, To Your Eternity, Bugie d'aprile, Arrivare a te) e 11 film (Your Name, Look Back, La forma della voce, Weathering with You, Voglio mangiare il tuo pancreas, Wolf Children, Il giardino delle parole, Maquia, 5 centimetri al secondo, Ride Your Wave, Josee). **Non cresce da sola**: è un oggetto diverso dagli altri preset, e va tenuto a mente.

Scartate perché il campione resta sporco: cucina (27, Laid-Back Camp), BL & yuri (77, Gundam: the Witch from Mercury).
