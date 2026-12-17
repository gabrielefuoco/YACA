Status: open
Type: task

# 32 — `broad` chiuso anche sul ramo `tema`, specializzazione costruttiva, max 2 slot

## Perché

Il 31,7% delle righe è VAGA (~200 su 630): nomi-mush di una parola («Anime» in 5 profili su 8,
«Natale», «Romantico», «Spazio», «Crudeltà») e nomi a tre slot («Bisessuale · Romantico · leggeri»).
Sono **200 righe che si possono guadagnare senza perdere righe** — è la miniera d'oro, non i 14,4% di
sbagliate. Il divieto di `broad` nudo **vale oggi solo per le righe nate da un concetto**, non per
quelle nate da `tema` (buco noto: sul profilo del proprietario la riga «Anime» sopravvive).

Secondo difetto: nel pool `utilita` = **`confidenza`**, che non premia la specificità del nome: una
riga vaga con 4 semi batte una nicchia precisa con 2 semi.

## Cosa fare

1. **`BROAD_NON_NUDO` su tutti i rami, `tema` incluso**: un concetto `broad` (mappa `broad-specific.json`)
   non può essere il nome da solo, da qualunque ramo nasca la riga.
2. **Specializzazione costruttiva** `Broad × {Genere, Tono}`: tabella curata di 20-30 coppie (es.
   `Romantico` → *Commedie romantiche* / *Drammi romantici*; `Spazio` → *Fantascienza nello spazio*;
   `Natale` → *Commedie natalizie*; `Anime` → *Anime · Seinen* / *Anime · Slice of life*) — entra se
   l'intersezione copre ≥2 semi **e** ≥25 titoli nel canone **e** la testa conferma ≥4/5.
3. **Max 2 slot nel nome**: niente faccette sopra composti (`A · B · qualificatore` vietato).
4. **`utilita` del pool con la specificità**: sostituire `confidenza` con
   `Q(r) = P_eff(r) · S_spec(r) · min(1, L*/12)^0.35 · (1 + 0.15·1[loved/liked])` (formula del
   seniore, §2.2 di `risp.txt`), con i due regimi (sotto K_min=7 per medium: soglia Q ≥ 0,55; sopra:
   Q ≥ 0,72).

## Accettazione

- Nomi `broad` nudi o a 3 slot: **0** su tutto il banco (compreso il profilo vero, dove «Anime» deve
  sparire o specializzarsi).
- VAGHE: da 31,7% a **≤ 22%** (misurato in cieco); righe totali **non in calo** (+40/+80 attese).
- Il pool cresce: mediana ≥ 16 per profilo, `P_eff` ≥ 15; 0 righe <4/5.
- `test_broad_non_esce_nudo_anche_da_tema`, `test_massimo_due_slot_nel_nome`,
  `test_la_specializzazione_e_verificata_in_testa`.

## File

`services/graph/interessi.py` (`scaffali`, `costruisci_pool`), `tassonomia.py`, `parametri.py`.
