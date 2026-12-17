Status: open
Type: task

# 37 — Latenza sotto 2,2 s senza perdere righe né purezza

## Perché (misurato)

Il giro 8 ha portato il banco da 630 a 691 righe e `Purity@12` a 99,9%, i doppioni a 0 — ma la
**latenza media per chiamata è raddoppiata: 1.801 → 4.029 ms** (budget di prodotto 2.500 ms).

Cause misurate dallo slave del giro 8 (ablation, macchina carica — da rifare a macchina scarica):
- il **cancello finale** (`cancello_finale_righe`, ora in `scaffali` due volte: dopo l'ordinamento e
  in fondo dopo fusione + filtro) con RBO O(n²): **~0,9 s** per chiamata;
- la **definizione calibrata di `broad`** ammette più blueprint: 3,1 s senza vs 4,1 s con.

## Cosa fare

1. **Profilare prima di toccare**: `cProfile` su 3-4 chiamate (2 profili × 2 medium) del banco,
   e riportare le prime 12 voci per *cumtime* e *tottime*. Il numero di riferimento è la latenza
   media **a macchina scarica** (ripetere 3 volte, mediana).
2. **Rendere il cancello finale O(|pool| · |top-12|)** invece di O(n²) con RBO: le scorciatoie
   già ci sono (set disgiunti → RBO 0); verificare dove finisce il tempo (la costruzione degli
   insiemi? la fusione? il doppio passaggio?). Se il secondo passaggio (dopo fusione) è quello
   costoso, calcolare le collisioni **incrementali** solo per le righe toccate dalla fusione.
3. **Non duplicare lavoro**: `costruisci_pool` (che già gira col cancello) e `scaffali` fanno lo
   stesso controllo; un solo punto, o memoizzazione per `(profilo, medium)`.
4. **Se il costo fossa nei blueprint**: `BLUEPRINT_MAX` effettivo e il `CONCETTI_QUOTA_CANDIDATI`;
   misura l'ablation per `BLUEPRINT_MAX` ∈ {16, 24, 32} e riporta righe/Purity/tempo di ciascuno.

## Accettazione

- **Latenza media ≤ 2.200 ms** (mediana a macchina scarica su 40 profili × 2 medium), da 4.029.
- **Righe servite = 691** (±2), `Purity@12` ≥ 99,9% (min ≥ 66,7%), doppioni 0 (overlap@12>2 = 0),
  0 righe da 1 seme, 0 nomi a 3 slot: **nessuna regressione di risultato**.
- Determinismo: due `PYTHONHASHSEED` → dump identico (a meno di `ms`).
- Report: la tabella del profilo (top 12 per cumtime), le ablazioni misurate, e il prima/dopo di
  latenza (3 × 40 profili).

## File

`services/graph/interessi.py` (cancello finale, fusione, `costruisci_pool`), `parametri.py` se serve.
