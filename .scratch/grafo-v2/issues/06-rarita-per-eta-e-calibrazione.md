Status: open
Type: task
Blocked by: 02

# 06 — Rarità corretta per età + popolarità calibrata per utente

## Perché

Due difetti distinti, oggi confusi in un unico `SI(i)^0,50`.

**a) `vote_count` confonde età e nicchia.** Un film del 2026 con 1.200 voti non è raro: ha avuto pochi mesi.
Misurato sul profilo reale con `γ = 0,75`: la riga blockbuster è diventata una riga di **uscite recenti**
(`Mortal Kombat II` 2026, `Rebel Moon 2`, `TRON: Ares`) più un B-movie del 1987 (`Masters of the Universe`,
1.181 voti, voto **5,91**). Il termine di qualità `Q` attenua ma non elimina: con `M = 300` un titolo da 1.181
voti resta a 6,03 bayesiano, cioè `Q = 0,80`.

**b) un unico γ per tutti è concettualmente sbagliato.** Il futuro reale degli utenti è **44,8% testa**
(59,5% film, 26,9% serie). Applicare la stessa penalità a chi guarda blockbuster e a chi guarda nicchia punisce
il primo e sottocalibra il secondo. Misurato: `γ = 0,50` costa 0,36 pp di recall e porta `slot-testa` al 38%,
**sotto** il tasso naturale.

## Cosa deve uscire

**a) `rarita_corretta_per_eta(VOT, ANNO, is_tv)`** (§D.14, codice pronto): `z_pop` = z-score di `log1p(VOT)`
dentro la **coorte d'età** (anno per anno negli ultimi 10, poi a passi di 5, fallback globale se la coorte ha
< 30 titoli), poi `SI_age = 0.35 + 0.65·σ(−z_pop/2)` ∈ [0,35; 1]. Precalcolata allo startup di `Engine`
(~5 ms su 76.497 nodi), +0,6 MB.

**b) `Q(i)` asimmetrico** (§D.14, bonus): nessun boost sopra 7,0 ma penalizzazione netta sotto 6,2 —
`clip((bayes − 5.5)/1.5, 0.25, 1.0)^1.5`. Così un B-movie da 5,9 scende a `0,14×` mentre un film da 7,0 non
viene surclassato da un 8,3 solo perché più mainstream.

**c) Popolarità calibrata per utente** (§D.13.1, Steck 2018): dalla storia dei semi dell'utente stimare
`p_u(f)` sulle 3 fasce `[testa, mezzo, coda]` con smoothing di Dirichlet `κ = 5` verso il prior del medium;
poi, nel re-ranking dei top-20 di ogni riga **dentro un gate sui top-80 candidati PPR**, selezionare greedy
massimizzando rilevanza meno divergenza di Jensen-Shannon fra la distribuzione della riga e un target
**leggermente** spostato verso la scoperta (`shift −0,10` sulla testa, **non −0,50**).

**d) `γ` si rimisura** sulla nuova `SI_age`: il valore 0,50 era scelto su `vote_count` grezzo. Punto di
partenza suggerito dal senior `γ ∈ [0,25; 0,35]` con `SI_age`; il banco decide, e il numero va in
`parametri.py` con l'IC 95%.

## Cosa NON deve uscire

- **Non toccare `RARITA_QUALITA_DELTA`** in questo ticket: il termine `Q` cambia forma (asimmetrico) ma resta
  un esponente misurato a sé.
- La calibrazione **non deve introdurre titoli fuori tema**: agisce solo dentro il gate dei top-80, e i cap
  saga/regista si applicano dopo, come oggi.
- Non usare la data di uscita come "freschezza" (`eta_giorni` è l'età del *segnale*, non del titolo).
- Niente nuova dipendenza: `scipy.stats` basta.

## Come si verifica

1. **`pop_jsd` −40%** e `head_share` **~40–44%** (contro il 44,8% reale del futuro) sul banco v2, senza
   `recall_320` sotto −0,3 pp — l'obiettivo del senior è «recupera da 21,93% verso 22,5%+».
2. **Caso 2026 spento**: sul profilo reale la riga blockbuster non deve più contenere `Mortal Kombat II`,
   `TRON: Ares`, `Rebel Moon 2` nella top-5 per il solo fatto di essere recenti.
3. **Caso B-movie spento**: `Masters of the Universe` (5,91) non deve entrare nei primi 20.
4. **Caso nicchia**: un utente con storia di nicchia deve ricevere `head_share` basso (atteso ~15%), non il
   globale.
5. Test unitari: `SI_age` di un film 2026 con 1.200 voti **non** deve essere più alto di quello di un film 1995
   con 1.200 voti; `rarita_corretta_per_eta` invariante a una traslazione uniforme degli anni.

---

## Riferimento Senior

§D.13 (i tre approcci e il codice della calibrazione: `p_u(f)` con Dirichlet, JS, gate), §D.14 (codice
`rarita_corretta_per_eta`, il bonus su `Q`), §0.3 (la critica a `SI^0.50 + Q^1.0`), §5.8 dell'handoff (rarità
contro recenza), §3.2 (i numeri del banco che motivano il cambio).
