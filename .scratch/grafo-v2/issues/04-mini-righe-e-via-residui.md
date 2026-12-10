Status: open
Type: task
Blocked by: —

> **SPLITTO IL 09/12/2026.** Il ticket aveva due metà con dipendenze diverse. La misura l'ha reso
> evidente: `Oppenheimer` (l'unico `liked` del profilo reale) resta isolato **con qualunque clustering** —
> affinità massima 0,133 — quindi oggi non produce nessuna riga né con la ricetta servita né con il
> Correlation Clustering. Le mini-righe per i segnali forti sono **additive** e non dipendono dal ticket 03:
> si fanno subito (04a). La rimozione della passata residua invece presuppone che i gruppi coesi si servano
> da soli, quindi resta dopo il 03 (04b).
>
> - **04a — mini-righe per `loved`/`liked` isolati**: additivo, workable sul clustering attuale. È questa
>   che riporta `Oppenheimer` e `Chien 51` in home.
> - **04b — via la passata residua**: solo dopo il 03, perché senza il clustering nuovo servirebbe meno righe
>   e si perderebbe recall (misurato: la passata compra +46 posti, densità 36% della media).

# 04 — Mini-righe per i `loved`/`liked` isolati (04a), poi via la passata residua (04b)

## Perché

La passata residua (`RESIDUI_FLOOR`, `RESIDUI_JACCARD_ACCORPA`, `RESIDUI_MAX_RIGHE`, la funzione
`_diversifica_titoli` chiamata due volte e il blocco `indici_residui` in `interessi.scaffali`) è un rimedio a
valle di due difetti a monte — il floor che scarta e la soglia che incatena — che il ticket 03 elimina. Il
senior la chiama «pezza» e ha ragione: le sue righe hanno **densità marginale 36% della media**.

Ma la passata era anche l'unico meccanismo che realizzava il requisito del proprietario «**niente buttato:
ogni film/serie/anime deve contribuire, anche se la riga non viene restituita**». Toglierla senza sostituto
riporterebbe 5 film su 18 e 3 serie su 29 a contribuire **zero**.

Con il clustering nuovo i gruppi coesi si servono da soli; ciò che resta fuori sono i **semi isolati**:
sul profilo reale `Chien 51` (loved), `Oppenheimer` (liked), `Cyrano`, `Matilda`, `Chiedimi se sono felice`
(tutti `library`); sulle serie `Avatar—Aang` (liked), `D-Gray-Man`, `Norn9` (library).

## Cosa deve uscire

**Decisione del 09/12/2026:** via la passata residua, dentro le mini-righe per i segnali forti.

1. **Rimozione dichiarata** di `RESIDUI_*` da `parametri.py` (con la nota «rimosso: sostituito dalle mini-righe,
   la cui ragione sta nel ticket 04 della mappa grafo-v2») e del blocco in `interessi.scaffali`.
2. **Mini-riga per un isolato `loved` o `liked`**: `cap = 20` titoli (non 60), nome «Perché hai amato X» /
   «Perché ti è piaciuto X», `nome_fonte = 'perche_hai_visto'`, `catalog_id` stabile
   `yaca_<tmdbId>_<medium>`, **massimo 3** per profilo, **in coda** all'ordinamento.
3. **Un isolato in sola `library` NON genera riga.** È la decisione, e va scritta nel contratto e nei doc:
   una lista di desideri non è un gusto (è lo stesso principio già dichiarato in `parametri.py` per
   `PESO_TIPO`, ticket 02).
4. **Contabilità onesta**: `statistiche.semi_coperti` deve contare i semi delle righe **servite** (dopo i
   filtri `anime`/`kids`), non quelle calcolate e poi svuotate. Oggi il modo `serie` dichiara `27/29` mentre
   gli 11 anime non compaiono in nessuna riga: il numero onesto è `18/29`. Aggiungere eventualmente
   `semi_non_serviti` con i nomi.
5. Il `n` del budget dinamico (ticket 05) deve includere le mini-righe.

## Cosa NON deve uscire

- Le mini-righe **non** devono entrare nel conteggio dei semi «coperti» come se fossero un interesse: sono
  righe di servizio, e il report lo dice.
- Non reintrodurre `PROFILO_PESO` per far contribuire gli isolati: è misurato negativo (20,67% → 20,47% a
  0,15 e **più popolare**, non meno) e il proprietario ha scelto la strada delle mini-righe.
- Nessuna mini-riga per `watched` isolato: sarebbe indistinguibile da un errore.

## Come si verifica

1. **Copertura dei segnali forti** sul profilo reale: `loved` 4/11 → **≥ 10/11**; `liked` 3/4 → **4/4**.
   Sonda: `.scratch/grafo-cataloghi/contributi.py` (misura, per ogni seme, in quale riga finisce e quanta
   massa porta).
2. **Nessuna regressione sul banco v2**: `recall_320` non sotto −0,3 pp; `n_shelves` atteso in aumento
   (13,4 → ~14–15 con le mini-righe), `redundancy` non in aumento.
3. Le righe servite restano **mono-medium** e con `titoli` non vuoti; `semi_coperti` coerente con
   `semi_membri` (test dedicato: nessun seme contato se la sua riga è stata svuotata dai filtri).
4. `py -m pytest services/graph/tests -q` — `test_passata_residua_aumenta_copertura_e_righe` va **sostituito**
   da un test che verifica la nuova regola (isolato loved → riga; isolato library → nessuna riga).

---

## Riferimento Senior

§A.3 (tabella delle opzioni per il seme isolato: fusione coatta **no**, contributo come peso di profilo **no**
perché già bocciato, espansione 1-hop solo diagnostica, **riga dedicata filtrata per intensità di segnale →
soluzione raccomandata**), §0.1 (la passata residua come pezza), §5.4 dell'handoff (la statistica che mente).
