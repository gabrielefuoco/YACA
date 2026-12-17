Status: open
Type: task

# 07 — Un solo tema per riga: canonico, in mappa, calcolato su ciò che la riga mostra

## Perché (dalla code review del giro 01-06)

Oggi «tema» indica tre cose diverse, calcolate in tre punti diversi:

| dove | cosa calcola | conseguenza misurata |
|---|---|---|
| veto nel clustering (`_prova_catalogo_moltiplicatore`) | keyword condivisa con **idf ≥ 5** | accetta `aftercreditsstinger` (5 semi su 21 dei film di REOZrGNRr3) e rifiuta `anime`, `based on manga`, `magic` (idf 2,97-4,3): **i film del profilo reale scendono da 7 righe a 4** |
| nome (`_tema_dai_membri` → `assegna_etichetta_cluster`) | il tema dell'**intero cluster**, anche dei membri dell'altro medium | `05_congruo series` si chiama «Internet» con 5 serie che non contengono `internet` |
| guardia (`RIGA_TESTA_*`) | «**uno qualunque** dei temi in 3 dei primi 5» | 96,5% con la definizione larga, **76,2%** col tema che dà il nome |

## Cosa fare

**Una definizione, una funzione, un posto.** `tema_riga(shelf) -> tuple[keyword, ...]` (la prima è il tema **principale**, le altre i secondari), calcolata **dopo** la camminata, sui **semi della riga nel suo medium** e sui **suoi primi `RIGA_TESTA_N` titoli**:

1. candidate = keyword condivise da ≥ `max(2, ceil(n_semi/2))` semi della riga **e** presenti in ≥ 1 dei primi 5 titoli serviti;
2. **obbligo: la keyword ha un'etichetta in `ETICHETTE_KW`** (le `STRUCTURAL_KEYWORDS` sono fuori già dal ticket 01). Questo sostituisce la soglia idf come *criterio di ammissione*: la spazzatura strutturale non forma cluster perché non è nominabile;
3. `CLUSTERING_TEMA_IDF_MIN` (5,0) resta solo per **ordinare** i candidati (più raro = più specifico) e per scegliere il principale.

La stessa `tema_riga` alimenta: (a) il veto nel clustering (coppia ammessa se i due semi condividono ≥ 1 keyword **in mappa** — qui il calcolo è pairwise e senza titoli, perché la camminata non è ancora avvenuta), (b) il nome, (c) la guardia, (d) `_riordina_per_tema`. Il nome di una riga **non può essere** una keyword che i titoli serviti non hanno.

Per il veto pairwise il tema si calcola solo sui semi; per nome/guardia/riordino su semi + titoli. In **entrambi** i casi la keyword deve essere in mappa.

## Accettazione

- **Profilo reale** (`/tmp/payload_reale.json` sul mate, copia in `.scratch/payload_reale.json`, script `.scratch/tema-prima/reale_vero.py`): film ≥ 6 righe nominate (atteso: *Anime*, *Magia*, *Mondi paralleli*), serie ≥ 7 nominate; nessuna riga con nome non contenuto nei titoli del suo medium.
- Banco (40 profili, `pota100-lineare`): righe con nome diverso dal tema calcolato sui titoli del medium: **0**. Tema principale in ≥ 3 dei primi 5 titoli: **≥ 90%**.
- Coppie di semi ammesse solo da keyword strutturali: **0**.
- `test_il_nome_di_una_riga_e_presente_nei_titoli_del_suo_medium` verde; `test_un_cluster_su_aftercreditsstinger_non_esiste` verde.

## File

`services/graph/interessi.py` (`_tema_dai_membri`, `_maschera_keyword_rare`, `_prova_catalogo_moltiplicatore`, `_riordina_per_tema`, guardia in `scaffali`), `etichette_kw.py` (esporre l'insieme nominabile).
