# Handoff YACA v5 — dopo il test sul pannello (25/12/2026, profilo «Film e serie»)

> **Perimetro**: solo YACA (`src/api/`, `src/cura/`, `src/profilo/`, `src/libreria/`, `src/library/`, `services/graph/`, `docs/`). Nessun LLM in YACA. Nessun dettaglio FuegoLAB.
> **Origine**: report `report-team-sviluppo-agente-2026-12-25.md` (test reale dopo il rilascio v4: ignora_seme, modifica_cura, semi/dettagli, analizza_home v2 funzionano).

---

## 1. Righe del motore spente: anteprima rotta e impossibilità di eliminarle/nasconderle (ALTO)

**Fatto verificato**: dopo `riga.stato { acceso: false }` su una riga del motore (le 5 anime spente), il pannello di FuegoLAB chiede l'anteprima di quella riga con `POST /api/configurazione/anteprima { id: "yaca_5ce9573d88_series", type: "series", profileId }` e YACA risponde **`404 non_trovato — Catalogo sconosciuto: yaca_5ce9573d88_series`**, perché una riga spenta non entra nel manifest del profilo. La riga resta in `/rows` con `stato: "spenta"` e `catalog_id`, quindi in pannello compare barrata con «Anteprima non disponibile: Catalogo sconosciuto: …». Inoltre una riga motore spenta **non si può eliminare** (resta per sempre).

**Richiesta**:
1. **Anteprima di una riga spenta**: `POST /api/configurazione/anteprima` accetta anche un `rowId` (o `catalog_id`) di riga presente in `/rows` ma spenta e restituisce le card dei titoli dell'ultima istantanea in cui era accesa (o i `titoli` salvati nella riga), con un campo `spenta: true`; in alternativa un errore strutturato `riga_spenta` (non `catalogo_sconosciuto`). Vale anche per `POST /api/configurazione/anteprima { id }` di un catalogo disattivato.
2. **Rimuovere/nascondere una riga motore**: nuova operazione di cura (o endpoint) per eliminare dal profilo una riga del motore spenta — es. `riga.elimina { rowId }` (solo se `stato: spenta`, oppure spegne+nasconde) oppure `riga.nascondi` con `nascoste` escluse da `/rows`, `/compile` e manifest; in alternativa `riga.togli { rowId }` su riga motore già spenta la rimuove davvero invece di essere idempotente. Deve essere reversibile (tornare all'automatico con `cura.svuota` la fa ricomparire) e non toccare le righe accese.
3. `/rows` espone `anteprimabile: boolean` (false per righe spente senza catalogo) così il client evita la chiamata.

---

## 2. Libreria: override/rimozione di un item risolto male + diagnostica sync (MEDIO)

**Fatto verificato**: `ignora_seme("tv:12477")` esclude il seme dai gusti, ma l'item resta in libreria Stremio come `tv:12477` «Fourth Reading» (News): l'agente non può correggerne la risoluzione né rimuoverlo. Inoltre il sync può produrre doppioni ambigui: *Scrubs* è arrivato come `tv:295778` (revival 2026, amato) mentre esiste anche `tv:4556` (serie 2001, vista) — stesso titolo, due schede, nessun avviso.

**Richiesta**:
1. **Override di un item di libreria**: endpoint per correggere la risoluzione di un item di libreria (es. `POST /api/profilo/libreria/:itemId/override { itemId, medium }` o `{ da, a }`) o per rimuoverlo (`DELETE /api/profilo/libreria/:itemId`), con effetto su `/seeds` e `/libreria`; oppure estendere le regole `ProfileSeedRule` anche agli item di libreria.
2. **Riassunto sospetti**: `GET /api/agent/v1/state` (o `seeds`) include `libreriaSospette` / `risoluzioniSospette: [{ itemId, rawItemId, titolo, motivo, chiaveSuggerita? }]` così l'agente lo vede in `stato` senza chiamare `libreria` a ogni giro.
3. **Diagnostica sync titoli ambigui**: durante l'ingest Stremio, se lo stesso titolo normalizzato corrisponde a più schede TMDB (stesso nome, anni/ID diversi — es. Scrubs 2001 vs 2026) o se un item ha `risoluzione.ok=false`, salvare un avviso (`risoluzione: { ok:false, motivo: "titolo-ambiguo", alternative: [...] }`) visibile in `/api/profilo/libreria`.
4. **`ignora_seme` non basta per la libreria**: documentare se un item ignorato resta visibile in libreria; almeno `risoluzioneSospette` deve citarlo.

---

## 3. Dettagli dei titoli serviti (non solo dei semi) in `/rows?dettagli=1` (MEDIO)

**Fatto verificato**: per verificare il vincolo «no anime» su *tutte* le righe accese, `semiDettagli` copre solo i semi dichiarati; i titoli serviti dalla riga (fino a 60) non hanno `anime`/generi. L'agente può controllare solo i semi.

**Richiesta**: con `GET /api/agent/v1/rows?dettagli=1`, esporre anche i `titoli` della riga arricchiti (es. `titoliDettagli: [{ chiave/tmdbId, medium, titolo, anno, generi, anime }]` per i titoli restituiti) oppure aggiungere `anime: boolean` a ogni voce di `titoli`; se i titoli sono troppi, dare `titoliDettagli` per i primi N con `totale` (il client chiede già `righe` con `titoliMax` 0..60). Stessa informazione utile in `POST /api/configurazione/anteprima` (campo `anime` nelle card) per verificare a colpo d'occhio una riga.

---

## 4. Minori

- **`GET /rows`**: già `semiChiavi`/`semiDettagli`; confermare che `stato` "spenta" non impedisca la lettura di `titoli` (serve al client per il fallback senza poster).
- **`/istantanee`**: la riga dell'istantanea potrebbe portare `stato`/`origine` come `/rows` (utile per ripristini mirati).
