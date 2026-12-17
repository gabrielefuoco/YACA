Status: open
Type: task

# 16 — Il formato è un prefisso, non un concorrente

## Perché

`anime` ha idf 2,97 ed è presente in 5/5 dei titoli di qualunque riga anime: batte sempre un tema
specifico (`dark fantasy` idf 6,00, 2/5). Sul banco **22,8% dei nomi contiene una parola di formato**
(`Anime`, `Dal manga`, `Dalle light novel`). Sul profilo reale la riga dei seinen si chiama «Anime
shōnen» mentre il suo tema contiene `dark fantasy` e `seinen`.

## Cosa fare

1. Le etichette di **formato** (`Anime`, `Dal manga`, `Dalle light novel`, `Animazione 3D`,
   `Animazione per famiglie`… quelle che il ticket elenca in `ROLE_FORMATO`) **non partecipano** alla
   gara dei nomi: non possono essere il nome da sole.
2. Il tipo si applica come **prefisso condizionale**: `Anime · <Tema>` se
   `quota_anime(testa) >= FORMATO_PREFISSO_QUOTA (0.80)` **e** non siamo in modo `anime` **e** il
   prefisso non è già implicito nel tema (Isekai, Shōnen, Mecha) **e** il totale sta in
   `NAMING_MAX_CHARS` (32). Altrimenti il tema nudo.
3. Se il tema da solo è una parola di formato e non c'è un tema di contenuto con copertura ≥3/5, il
   nome resta il formato **senza prefisso** (nessun «Anime · Anime»).

## Accettazione

- Sul banco: nomi che sono **solo** una parola di formato quando esiste un tema di contenuto ≥3/5: **0**.
- Nomi > 32 caratteri: **0**.
- Profilo reale: la riga dei seinen non si chiama più «Anime shōnen» se `dark fantasy`/`seinen` copre la
  testa; le due righe anime diventano `Anime · <tema>` **solo** se il tema esiste.
- `test_il_formato_non_vince_su_un_tema_di_contenuto`, `test_il_prefisso_rispetta_i_32_caratteri`.

## File

`services/graph/etichette_kw.py` (`ROLE_FORMATO`), `tassonomia.py` (naming), `interessi.py`
(rendering del nome), `parametri.py` (`FORMATO_PREFISSO_QUOTA`).
