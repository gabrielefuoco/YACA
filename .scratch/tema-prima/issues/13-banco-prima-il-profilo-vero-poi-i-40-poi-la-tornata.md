Status: open
Type: task
Blocked-by: 08, 09, 10, 11, 12

# 13 — Banco: prima il profilo vero, poi i 40, poi la tornata in cieco

Sostituisce il ticket 06, le cui accettazioni erano ambigue (review A): "righe con nome" contava o no le mini-righe, "tema in testa" non diceva *quale* tema, e il baseline girava con `pota16`.

## Ordine (stesso dell'utente: «prima il mio profilo, poi le cronologie generate»)

**Passo 1 — profilo vero.** `.scratch/payload_reale.json` (21 film + 41 serie, dal mate), script `.scratch/tema-prima/reale_vero.py --json …`. Si guarda a occhio, riga per riga: nome, tema, primi 6 titoli. Si confronta con l'elenco delle righe buone precedenti (*Anime shōnen*, *Isekai · Magia*, *Dark fantasy*, *Fantascienza post-apocalittica*, *Magia*, *Animazione d'autore*, *Animazione 3D*, *Neo-noir*, *Medical drama*, *Supereroi*, *Sitcom*, *Altri come Avatar*): per ognuna, «c'è ancora / sostituita da X / sparita».

Gate per passare al passo 2: ≥ 10 righe nominate, nessun nome contraddetto dai titoli, nessuna delle righe buone sparita senza sostituto ragionevole. Se il gate fallisce, **si ferma tutto**: non ha senso giudicare 40 profili con una versione che sul profilo del proprietario non regge.

**Passo 2 — i 40 profili**, metriche **oggettive** con definizione unica (`misura.py`, env di produzione `YACA_TRANSIZIONE_PATH` / `YACA_VICINI_PATH` **e** `ASSI_CANONE_PATH` / `KW_TFIDF_DIR`):

| metrica (definizione) | base | obiettivo |
|---|---|---|
| righe servite per profilo (nominate + mini) | 23,6 | 12-18 |
| profili sotto 12 righe | 0 | **0** |
| righe nominate / righe di cluster | 50,2% | **100%** |
| righe nominate / righe servite (mini escluse dal denominatore) | 50,2% | ≥ 95% |
| tema **principale** in ≥ 3 dei primi 5 titoli | — | ≥ 90% |
| nome diverso dal tema calcolato sui titoli del medium | — | 0 |
| mini-righe per profilo | 2,6 | ≤ 3 (`MINIRIGHE_MAX`) |
| tempo medio per chiamata | 2,77 s | ≤ 2,5 s |

Poi si rigenerano i dossier con `.scratch/tema-prima/genera_dossier.py --out .scratch/valutazione_sintetica/dopo2` (il «prima» con `pota100` esiste già in `…/prima/`).

**Passo 3 — tornata in cieco** (la lancia il master, non lo slave): 5 slave `pi` interactive, brief invariato `.scratch/briefs_sintetici/slave_1..5.md`, criterio BUONE / VAGHE / SBAGLIATE. Consolidamento con lo stesso script dei verdetti, tabella congrui / misti / random.

| giudizio | base (5 slave, 923 righe) | obiettivo | se non raggiunto |
|---|---|---|---|
| BUONE | 16,4% | **≥ 40%** | 25-40%: si riapre il ticket indicato dai difetti dominanti e si ri-misura; < 25%: si riporta tutto al master |
| SBAGLIATE | 26,2% | **≤ 8%** | |
| VAGHE | 57,4% | ≤ 35% | se > 35%: accorpare le etichette di nicchia (Ecchi/Harem/Dalle light novel) in una più larga — mappa, non codice |

## Deploy (solo a obiettivo raggiunto e con il via del proprietario)

Commit unico con `docs/CHANGELOG.md` in cima, immagine su GHCR, sul mate `docker compose pull && up -d --no-build` (sidecar `tmdb-lingue.json` già in `/srv/yaca/services/graph/data/`). Al primo avvio la cache delle liste è fredda (`impronta()` cambia). Rollback: `RIGHE_DA_TEMA=False` nel compose (ticket 09), non il revert.

## File

`.scratch/tema-prima/{misura,genera_dossier,reale_vero}.py`, `.scratch/valutazione_sintetica/`, `docs/CHANGELOG.md`.
