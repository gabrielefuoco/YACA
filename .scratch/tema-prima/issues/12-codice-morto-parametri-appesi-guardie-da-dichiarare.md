Status: open
Type: task

# 12 — Codice morto, parametri appesi, guardie da dichiarare

## Perché

Il ticket 04 ha ritirato la Regola 1 dal naming ma l'ha lasciata in piedi; la review B ha censito ciò che non serve più e ciò che è stato aggiunto senza dichiararlo.

## Cosa fare

**Da rimuovere** (elenco nominativo, va riportato nel report):
- `nomina_da_keyword_stabile` (`etichette_kw.py`, ~150 righe): nessun chiamante di produzione — il report del giro 01-06 diceva «la usa `nomina_cluster_calibrato`», **falso**. Restano i suoi test in `test_interessi.py:~1891-2030`: seguono la funzione.
- l'import di quella funzione in `tassonomia.py:35`;
- `bg_per_fascia` in `assegna_etichetta_cluster` (assegnato, mai letto) e `precalcola_bg_keyword_per_fascia` / `canon_bg` calcolati a ogni primo naming e buttati;
- i parametri `NAMING_KW_TOP_TITOLI`, `NAMING_KW_COPERTURA_MIN`, `NAMING_KW_COPERTURA_TITOLI`, `NAMING_KW_TITOLI_MIN`, `NAMING_KW_SECONDA_RAPPORTO` (servono solo alla funzione morta; `NAMING_MAX_CHARS` resta);
- `_IDF_KW_CACHE` dichiarato due volte (`interessi.py:306` e `~2283`).

**Da dichiarare in `parametri.py`:**
- `etichette_troppo_vicine`: due numeri magici (prefisso 6, lunghezza minima 4) fuori dai parametri, senza test; blocca 185 coppie di cui molte legittime (`Mitologia giapponese · Mitologia greca`, `Viaggi nel tempo · Viaggi spaziali`, `Film noir · Nordic noir`). Promuovere a `NAMING_VICINE_PREFISSO`, `NAMING_VICINE_MIN_LEN` e restringere il criterio a **parola intera uguale o contenimento** (così «Mitologia X · Mitologia Y» torna possibile, «Dark fantasy · High fantasy» resta bloccato per contenimento di `fantasy`). Test sul composto.
- `_margine_mini = 5` (`interessi.py:~3873`): `MINIRIGHE_MARGINE_CAMMINATA`.

**Da irrigidire:**
- `_RARE_MASK_CACHE` con chiave `id(X_kw)` e senza reference: se il GC riusa l'indirizzo, si riusa la maschera sbagliata. Chiave `(id, shape, idf_min)` + reference alla matrice (come `_IDF_KW_CACHE`), e svuotare entrambe quando `_carica_tfidf_keywords` ricarica un vocabolario.
- `_matrice_keyword_condivise` restituisce densa sotto 2000 semi e sparsa sopra: sempre densa (n = semi ≤ 500) o sempre sparsa.
- docstring di `_tema_dai_membri` («almeno metà dei semi») contro il codice (`max(2, ceil(n/2))`): allineare al codice, che è la scelta giusta.
- commento della guardia (C5): dire che una riga a 1 seme senza nome è la «mini-riga mascherata» e passa.

## Accettazione

- `git grep -n "nomina_da_keyword_stabile" services/` → 0 righe di produzione.
- Nessun parametro in `parametri.py` senza almeno un lettore in `services/` (script di controllo incluso nel test).
- `etichette_troppo_vicine("Mitologia giapponese", "Mitologia greca")` → `False`; `("Dark fantasy", "High fantasy")` → `True`.
- Suite: stessi verdi del giro precedente + i test nuovi; i 2 rossi preesistenti invariati.

## File

`services/graph/etichette_kw.py`, `tassonomia.py`, `interessi.py`, `parametri.py`, test.
