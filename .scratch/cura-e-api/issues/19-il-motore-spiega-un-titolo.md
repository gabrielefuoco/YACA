Status: open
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
