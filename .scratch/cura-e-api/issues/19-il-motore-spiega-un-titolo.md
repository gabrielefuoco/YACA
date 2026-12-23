Status: resolved
Type: task
Blocked by: —

# 19 — Il motore spiega: perché un titolo è tirato da quei semi

## Perché

Il punteggio di una riga è un PageRank personalizzato sui semi (`ppr_multi`, `camminata.py`),
**lineare** nella distribuzione dei semi: i contributi per seme si possono ricavare. Il motore
oggi non li espone in nessun posto — e senza, l'agente in chat non può rispondere a «perché
questo film è qui?».

**Decisione (grilling 23/12/2026):** solo i **contributi per seme**. Niente «canali» (affinità /
keyword / saga): servirebbe un sidecar offline costruito in build, e per un'etichetta non vale
l'artefatto.

## Cosa deve uscire

- `POST /spiegazione` in `services/graph/servizio.py` (come `/scaffali` e `/vicini`: stessa
  forma, stessa validazione, `ok`/`errore` in italiano).
  - Body: `{ semi: [...stessi oggetti di /scaffali...], candidato: { key? tmdbId?, medium? } }`.
  - Risposta: `{ ok: true, punteggio, contributi: [{ key, tmdbId, peso, attivazione, contributo }],
    versioni: { artefatto, ricetta } }`.
    - `peso`: il peso del seme come lo calcola il motore (`pesi_semi`, `camminata.py`);
    - `attivazione`: il PPR del seme **da solo** sul candidato (colonna singola in `ppr_multi`,
      normalizzata a somma 1);
    - `contributo` = `(peso / Σ pesi) * attivazione`; `punteggio` = **somma dei contributi**.
  - **Definizione onesta, scritta nel docstring**: è l'attivazione PPR **prima delle modulazioni di
    riga** (rarità, qualità, gate del profilo). Non è il punteggio finale della riga.
  - Errori: `semi` vuota o non lista ⇒ 400; seme senza `key`/`tmdbId` o chiave sconosciuta ⇒ 400;
    `candidato` senza `key`/`tmdbId`, o non nel canone ⇒ 400 (con messaggio chiaro).
  - Costo: B = numero di semi (≤ 20), una colonna per seme.
- **Nessuna modifica a `/scaffali` e `/vicini`**: i test esistenti restano verdi (parità).
- Test in `services/graph/tests/test_spiegazione.py`: i contributi sommano al punteggio; un seme
  che non tocca il candidato dà contributo 0; determinismo (stessi ingressi ⇒ stesso JSON);
  ingressi invalidi ⇒ 400; il candidato è fra i «tirati» da un seme vicino.

## Cosa NON deve uscire

- Nessun sidecar di canali, nessun artefatto nuovo, nessuna modifica a taratura/pesi/soglie.
- Nessuna camminata nuova: si usa `ppr_multi`/`pesi_semi` che ci sono già.

## Come si verifica

`py -m pytest services/graph/tests -q` (gli stessi 7 rossi preesistenti a parte); i test nuovi
verdi; il costo di una spiegazione misurato (una riga da 9 semi).

## Esito

Aggiunta la rotta `POST /spiegazione` (`esegui_spiegazione` + handler HTTP in `services/graph/servizio.py`), con helper `_valida_riferimento_titolo` per la validazione condivisa dei riferimenti a seme e candidato (`ALLOWED_CANDIDATO_KEYS`), senza modificare `/scaffali`, `/vicini`, `parametri.py`, `camminata.py` o `engine.py`.

- Definizione onesta nel docstring: attivazione PPR **prima delle modulazioni di riga** (rarità, qualità, gate del profilo), non punteggio finale della riga.
- Pesi calcolati tramite `Engine._prepara_semi_vettore` (che riusa `camminata.pesi_semi` e `camminata.calcola_peso_segnale`); attivazione per singolo seme tramite una sola chiamata batched a `camminata.ppr_multi` (una colonna per seme, normalizzata a somma 1); `contributo = (peso / Σ pesi) * attivazione`, `punteggio = Σ contributi`, ordinamento deterministico per `(-contributo, key)`.
- Errori 400 in italiano su `semi` vuota/non lista, chiavi sconosciute, semi o candidato mancanti/malformati/fuori canone; 503 se manca la transizione. Nel ramo 400 del socket HTTP su `/spiegazione` vengono inviati `Content-Length` e `Connection: close` per evitare attese su `HTTP/1.1`.
- Verifica: `services/graph/tests/test_spiegazione.py` **27 passed in 2.74s**; `py -m pytest services/graph/tests -q` **386 passed, 7 skipped, 7 failed** (esattamente i 7 rossi preesistenti).
- Costo misurato (grafo reale, 9 semi, 5 esecuzioni dopo warmup): **min=115,1 ms, med=120,4 ms, max=125,8 ms**.
