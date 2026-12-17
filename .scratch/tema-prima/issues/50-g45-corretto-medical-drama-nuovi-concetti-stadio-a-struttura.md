Status: open
Type: task
Blocked-by: 49

# 50 — G13-4: G45 corretto — `medical_drama` allargato, 2 concetti per i film di `REOZrGNRr3`, Stadio A «struttura ok + ≥4 vicini»

## Perché

Sul profilo reale `REOZrGNRr3` restano 37 semi su 60 esclusi (copertura 23/60). Due blocchi esatti
(`risp4.txt` §1.5):
- **`Scrubs` → `Medical drama` cade sulla conferma**: `medical_drama` ha solo 6 keyword
  (`hospital`, `doctor`, `surgeon`, `medical drama`, `nurse`, `emergency room`); mancano `medicine`,
  `medical`, `physician`, `paramedic`, `clinic`, `surgery`, `medical student`, `medical resident`,
  `hospital drama`, `medical comedy`.
- **`Overlord` non ha `isekai` fra le keyword TMDB**: lo Stadio A lo scarta perché
  `valuta_titolo(Overlord)` è FALSE per **tag TMDB mancante**, non per violazione strutturale.
- I film esclusi (*Avatar 2+3*, *Chien 51* + *Figli dell'IA*) non hanno un concetto `X_struct` adatto.

## Cosa fare (`risp4.txt` §1.5, §3.3, §3.4)

1. **`strutturali.py`**:
   - `medical_drama`: `req_keywords_any` allargato a `{"hospital","doctor","surgeon","surgery","medical","medical drama","medicine","physician","nurse","emergency room","paramedic","clinic","hospital drama","medical student","medical resident","medical comedy"}` +
     `forbid_genres={16,27,99,10764}`;
   - due concetti nuovi: `scifi_avventura` (`"Fantascienza e avventura"`, `medium="movie"`,
     `anime=False`, `req_genres_all={878,12}`, `forbid_genres={16,27,35,99}`) e
     `intelligenza_artificiale` (`"Intelligenza artificiale"`, `medium=None`, `anime=False`,
     `req_genres_any={878,10765}`, `forbid_genres={16,10751,35,99}`,
     `req_keywords_any={"artificial intelligence (a.i.)","android","robot","cyborg"}`);
   - ricostruire `x-struct.npz` + manifest.
2. **Stadio A** (`risp4.txt` §3.4 `assorbi_orfani_con_struttura`): distinguere
   **violazione strutturale** (mai assorbibile) da **tag TMDB mancante**:
   - `struttura_compatibile(r)` False → scartato;
   - `valuta_titolo(r) == 1` e legame nel grafo → assorbito (membri + restart se forte, come oggi);
   - `valuta_titolo(r) <= 0` **ma** `struttura_compatibile(r)` True **e** ≥4 vicini diretti in
     `W_aff` fra i primi 12 titoli della riga → assorbito **solo in `semi_membri`** (copertura, 0
     intrusi nei titoli serviti; restart solo se la testa resta al 100% pura).
3. I due concetti nuovi sono spenti automaticamente se il loro bacino è < `bacino_min` o se non
   passano i gate.

## Accettazione

- Profilo reale `REOZrGNRr3`: *Scrubs* genera/entra in **Medical drama**; *Overlord* assorbito in
  *Isekai* (e *Ranma 1/2* in *Anime d'azione*); copertura semi **≥ 40/60 (≥66%)**; **≥ 5 righe
  film**; **0 FALSE** nei primi 12 di ogni riga del profilo reale.
- Banco: copertura semi ≥ 52% (da 44%); righe non sotto 600; **sbagliate non sopra 3,0%** nel cieco
  (se i concetti nuovi producono righe dubbie, spegnili e dillo con i numeri: meglio il gate che la
  quantità).
- Determinismo ok, latenza ≤ 1.300 ms; suite verde (+1 rosso preesistente); test:
  `test_medical_drama_allargato_prende_scrubs`, `test_stadio_a_assorbe_struttura_ok_con_vicini`,
  `test_stadio_a_rifiuta_violazione_structural`, `test_scifi_avventura_e_intelligenza_artificiale`.

## File

`services/graph/strutturali.py`, `services/graph/data/x-struct.npz` + manifest,
`services/graph/interessi.py`, `services/graph/parametri.py`, `services/graph/tests/`.
