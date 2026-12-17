Status: open
Type: task

# 40 — G10-3: generatore di blueprint strutturali (`X_struct`) e ripristino delle voci M3

## Perché

Il giro 8 ha provato 10 voci strutturali (Ghibli, Pixar, A24, Madhouse, MAPPA, KyoAni, …):
**8 su 10 con copertura 0**. Causa: i blueprint nascono **solo dai concetti-keyword dei semi**
(`_gruppi_c`); una voce con soli `companies`/`languages`/`DIR`/`GENRE_MASK` può solo rinominare,
non creare una riga. È la fonte più sicura di righe (fatti, `Purity@12` ~100%) e serve per
*Scrubs → Medical drama*, i due *Avatar*, ecc.

## Cosa fare

1. **`X_struct`** offline (matrici booleane CSR `T_struct`/`F_struct`, 76.497 × M_struct, ~150 KB):
   per ogni voce strutturale o CNF, l'estensione calcolata con `GENRE_MASK`, `canon.studi()`,
   `tmdb-lingue.json`, `DIR`, `ANIME`, `ADULTO`, tono, `X_kw`.
2. **Blueprint strutturali di prima classe** a runtime: proiezione dei semi sui concetti strutturali
   (`T_struct[seed_rows].sum(axis=0)`, <0,3 ms); ≥2 semi (o 1 `loved` col doppio sigillo del 41),
   bacino ≥25 nel medium, stessa camminata PPR + proiezione `T_struct`/`F_struct`.
3. **Ripristinare le 8 voci strutturali** rimosse (ora non fanno danno: hanno il generatore).
4. Aggiungere le voci via `Paese × Genere`, studi e registi dai preset (`mondo.js`, `genere.js`):
   target 20 voci candidate.

## Accettazione

- **≥ 12 voci strutturali su 20** generano ≥3 righe ciascuna sui 40 profili.
- **+40 righe** sul banco, `Purity@12 ≥ 98%`, e **≥ 85% buone** su un campione cieco delle sole
  righe strutturali.
- Le 8 voci ripristinate hanno copertura > 0.
- Latenza ≤ 1.800 ms.
- `test_la_matrice_strutturale_e_riproducibile`, `test_un_blueprint_strutturale_senza_keyword`.

## File

`services/graph/upstream/` (matrice), `services/graph/interessi.py` (blueprint), `tassonomia.py`
(voci), `canon.py` (lettura), `parametri.py`.
