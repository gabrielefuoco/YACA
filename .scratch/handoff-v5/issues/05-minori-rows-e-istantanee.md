Status: resolved
Type: task
Blocked by:

# 05 — Minori: `/rows` delle righe spente legge i `titoli`; `/istantanee` porta `stato`/`origine`

## Perché

Servono al client per il fallback senza poster e per ripristini mirati. Specifica:
[`../handoff-v5.md`](../handoff-v5.md) §4.

## Cosa deve uscire

1. **`GET /rows`**: confermare (con test) che una riga con `stato: "spenta"` espone comunque i
   suoi `titoli` (e `semiChiavi`/`semiDettagli` con `dettagli=1`) — serve al pannello per il
   fallback senza poster e per il ticket 01. Se oggi non li espone, esporli.
2. **`GET /api/agent/v1/istantanee`**: ogni riga dell'istantanea porta anche **`stato`** e
   **`origine`** come `/rows` (utile per ripristini mirati).
3. Test: `/rows` → riga `spenta` presente con `titoli` non vuoti; `/istantanee` → righe con
   `stato` e `origine`.

## Cosa NON deve uscire

- Nessun `docs/` (ticket 06). Non toccare `src/library/`, `services/graph/`.

## Esito

- Confermato con test che `GET /api/agent/v1/rows` di una riga con `stato: 'spenta'` espone comunque `titoli` e `semiChiavi` (e `semiDettagli`/`titoliDettagli` con `dettagli=1`).
- `GET /api/agent/v1/istantanee` (`elencaIstantanee` in `src/cura/compila.js`): ogni riga porta `stato` (`'spenta' | 'accesa'`, default `'accesa'`) e `origine` (default `'motore'`).
- Test in `tests/v5RigheEAnteprima.test.js`.
