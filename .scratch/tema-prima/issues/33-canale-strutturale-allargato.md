Status: open
Type: task

# 33 — Canale strutturale allargato: Paese × Genere, studi, registi

## Perché

Il pool si è assottigliato (14,5 per profilo, 8 per medium) e la copertura dei semi è scesa al 42,9%.
Il segnale strutturale è verificabile **al 100%** (fatti: paese, lingua, studio, regista, anno) e la
mossa che ha già funzionato una volta (Animazione d'autore 5/5 su Ghibli). I dati ci sono già:
`tmdb-lingue.json`, `tmdb-studi.json`, `DIR`, `GENRE_MASK` (ticket 31).

## Cosa fare

Aggiungere **15-25 concetti strutturali** verificabili senza keyword, dai preset già esistenti in
`src/catalog/presets/{mondo,genere}.js` (es. *Thriller coreani*, *Drammi francesi*, *Cinema britannico*,
*Animazione Pixar*, *A24*, *Studio Ghibli*, *Horror giapponese*, *Anime Madhouse/MAPPA/KyoAni*).
Ognuno dichiara `languages/countries/companies/directors` e un `GENRE_MASK` obbligatorio; entra solo se
si accende su ≥ 3 righe del banco con `Purity@12 ≥ 95%`.

## Accettazione

- Ogni voce nuova: righe generate sui 40 profili, `Purity@12`, e il verdetto su un campione cieco di
  20 righe (≥75% buone). Le voci che non spostano il pool di ≥ 1 riga/profilo **si tolgono**.
- Pool: **+1,0 riga/profilo** o più (da 14,5 a ≥ 15,5).
- Nessuna voce che duplica un concetto della mappa (controllo con `conflict-map.json`).

## File

`services/graph/tassonomia.py` (voci), `services/graph/upstream/` (eventuale estrazione), `parametri.py`.
