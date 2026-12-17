Status: open
Type: task

# 22 — Il gate del lift: un tag incidentale non può nominare una riga

## Perché (misurato sul nostro grafo)

Il *lift di quartiere* — `P(un vicino porta k | il titolo porta k) / P(porta k)` — dice se un tag è
**descrittivo** (chi guarda un film con quel tag ha vicini con lo stesso tag) o **incidentale**.
Misurato su `W` (vicini-top100, 76.497 nodi):

| tag | lift | | tag | lift |
|---|---|---|---|---|
| `new york city` | **1,05x** | | `neo-noir` | 6,49x |
| `1970s` | **1,63x** | | `martial arts` | 5,98x |
| `1960s` | **1,88x** | | `time travel` | 5,58x |
| `1980s` | 2,33x | | `christmas` | 7,65x |
| `anime` | **2,56x** | | `superhero` | 7,56x |
| `based on manga` | 3,35x | | `halloween` | 8,59x |
| `1940s` | 3,44x | | `dark fantasy` | 8,93x |
| `documentary` | 17,0x | | `zombie` | 14,85x |
| `madrid, spain` | 40,2x | | `ireland` | 42,0x |
| `vietnam war` | 41,0x | | `isekai` | 44,1x |

I giudici in cieco bocciano esattamente i tag a lift basso: *«Anni Quaranta» con Norimberga 2025*,
*«Anni Sessanta» con TINA*, *«Madrid» con un film svedese*. E `anime` a 2,56x spiega perché «Anime»
da solo è un'etichetta vuota (45 righe secondo un valutatore): non è un tema, è un formato.

## Cosa fare

1. **Artefatto offline** `services/graph/data/lift-etichette.json` (o `.npz`): per ogni etichetta della
   mappa e ogni voce di tassonomia, il lift calcolato **una volta** sul grafo (un prodotto sparso:
   `W_bin @ colonna_kw`, poi media su `deg`), con `manifest` (sha256). Script
   `services/graph/upstream/lift-etichette.py`.
2. **Il lift entra nel naming, non nel clustering**: una riga non può chiamarsi con un'etichetta il cui
   lift è sotto soglia. La soglia è **da scegliere con i dati**, non a occhio: fai lo sweep
   `{3, 4, 5, 6, 8}` su banco + profilo vero + audit e riporta, per ogni soglia, righe servite, nomi
   cambiati, `HeadPrecision@5`, e quali nomi si perdono e quali si guadagnano. Il default è quello che
   **massimizza la precisione senza scendere sotto 700 righe**.
3. **Ruolo**: le etichette di **ambientazione** (decennio, città, paese, epoca) hanno bisogno di una
   prova più forte del contenuto (il senior propone 3x la baseline della riga): se il lift non basta,
   il nome va rifiutato a favore del tema successivo, non forzato.
4. **I formati non si toccano**: `Anime`, `Dal manga` sono già un prefisso (ticket 16) e il loro lift
   basso non è un errore.

## Accettazione

- Il lift di 12 tag noti **riproduce** i valori misurati qui (tolleranza ±5%), con il comando.
- Sul banco: **0** righe nominate da un tag di ambientazione con lift < soglia; righe servite ≥ 700;
  `HeadPrecision@5` (minimo fra le parti) **≥ 92,1%** (non deve scendere).
- Profilo vero: nessuna riga persa fra quelle con nome confermato; se una riga cambia nome, il nuovo
  nome è confermato ≥3/5.
- `test_il_tag_incidentale_non_nomina`, `test_l_artefatto_del_lift_ha_la_forma_attesa`.

## File

`services/graph/upstream/lift-etichette.py` (nuovo), `services/graph/data/lift-etichette.json`,
`services/graph/tassonomia.py` (naming), `parametri.py` (`NAMING_LIFT_MIN`, `NAMING_LIFT_MIN_AMBIENTE`).
