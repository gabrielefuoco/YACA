# Mappa grafo-v3 — i quattro bug del Senior, e le due decisioni del proprietario

**Aperta**: 10/12/2026. **Origine**: la seconda risposta del Senior (`risppp.txt`) al `HANDOFF 2`.
**Natura**: correzioni di bug misurati + due decisioni di prodotto prese il 10/12.

## Destination

- **`ANIME` non è più un unico set di id numerici** applicato a film e serie: 2.242 falsi positivi su 2.361
  film marcati, di cui 876 per collisione con l'id di una *serie* anime (misurato il 10/12).
- **I film anime hanno una riga loro** nel modo `film`: non esclusi, ma **mai mescolati** ai film live-action
  (decisione del proprietario). I film «puri» non si contaminano, e Ghibli/Kon si vedono.
- **I nomi non cambiano quando cambiano i pesi**: le keyword strutturali (`sequel`, `based on novel or book`,
  `based on play or musical`) escono dalla mappa tematica, le righe non possono avere due nomi uguali, e il
  nome si ancora ai semi.
- **Le righe 100% watchlist** hanno un tetto, un rango più basso e un copy onesto («Dalla tua lista: X e Y»).
- **`RESIDUI_*` sparisce** o si giustifica: oggi è lo stesso algoritmo con la stessa soglia su un
  sottoinsieme, e `RESIDUI_JACCARD_ACCORPA` è morto (sostituito da `ACCORPA_RBO_*`).
- **La potatura**: non si ricostruisce il grafo prima del test da 2 minuti (`diagnostica_perdita_semantica` +
  `pota` ricavato da `vicini-top100.npz`), che dice se il tema viene potato o era già assente.

## Decisioni prese dal proprietario (10/12/2026)

1. **Animazione**: una **riga ad hoc per i film anime** nel modo `film`. Non si escludono (sono la sua passione
   e sono nei suoi semi), ma non entrano nelle righe dei film live-action: lo split sull'asse anime si applica
   alle righe di medium `movie`, come P2 fa per il medium.
2. **Righe 100% watchlist**: **tetto** (`WATCHLIST_RIGHE_MAX`), **rango più basso** (moltiplicatore su
   `Utility-MMR`), **copy onesto** («Dalla tua lista: X e Y» quando i semi sono tutti `library`). Il nome
   tematico, quando c'è, resta pulito.

## Ordine (dal Senior §6, con le dipendenze reali)

```
01 (ANIME in canon.py) ──┬── 02 (riga film anime)
                         └── (rigenerare metadati-canone.npz: ops, sul mate)
03 (nomi: strutturali fuori, dedupe, ancoraggio) ── 04 (righe library: tetto+rango+copy)
05 (RESIDUI: ablazione 2x2 e rimozione) ── 06 (potatura: diagnosi + pota 24/32, nessuna build)
07 (parametri e docs) — alla fine, tutti insieme
```

## Notes

Valgono le regole di `grafo-v2`: il banco è l'arbitro; ogni parametro con stato e misura; **mai junction**
dentro un worktree da integrare; le sonde misurano il **prodotto servito**, non le funzioni; il profilo reale
è smoke test, non set di calibrazione.

**Il fix `canon.py` richiede di rigenerare `metadati-canone.npz`**, che è un artefatto *servito*: la build va
fatta sul mate con i Parquet del volume, non nel worktree dello slave. Lo slave cambia il codice e aggiunge il
test con un fixture sintetico; la rigenerazione la fa il master.
