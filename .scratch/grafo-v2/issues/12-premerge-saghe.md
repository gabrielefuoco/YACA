Status: open
Type: task
Blocked by: 03

# 12 — Due capitoli della stessa saga sono lo stesso interesse

## Perché

Osservazione del proprietario il 09/12/2026 sulle righe del Correlation Clustering: **Avatar 2 e Avatar 3
finiscono in due righe diverse**.

Causa misurata: `Avatar2–Infinity War` = **0,296** e `Avatar3–Masters of the Universe` = **0,289** battono
`Avatar2–Avatar3` = **0,182**. Il correlation clustering massimizza l'accordo delle affinità, quindi preferisce
**due coppie** alla catena `{Av2, Av3, Infinity War, Masters}`. È la risposta giusta alla domanda che gli è
stata posta, e la risposta sbagliata al prodotto: due capitoli della stessa saga non sono due interessi, sono
lo stesso film visto due volte.

Il difetto è già costato un intervento a valle (il cap `DIVERSITA_SAGA_MAX` esiste per *evitare* sette Harry
Potter nella stessa riga). Qui serve l'inverso, e prima: **non separare ciò che è unito per costruzione.**

## Cosa deve uscire

**Pre-merge sulle `collection_id`**, prima o subito dopo il clustering:

1. dopo il Correlation Clustering, si prendono i cluster prodotti e si **uniscono quelli che contengono semi
   con la stessa `COLL > 0`** (union-find, un solo passaggio, nessuna transitività oltre le collezioni);
2. l'unione **non chiede permesso alla coesione**: una saga è un interesse per definizione. Va però
   **dichiarata** nel nome della funzione e nei parametri, perché è l'unica eccezione alla regola di §A.4;
3. se dopo l'unione un cluster supera `CLUSTERING_STAPLE_MAX_SEMI` (25), si applica lo split già esistente
   (θ+0,05) — così una collezione enorme non diventa un monolito;
4. le `collection_id` stanno **solo sui film** (`COLL` è presente sull'11,9% del canone). Per le serie non c'è
   nulla di equivalente nei metadati: **dichiararlo**, non inventare una euristica sui titoli.

## Cosa NON deve uscire

- Nessuna euristica sul titolo ("Avatar 2" e "Avatar 3" contengono "Avatar"): fragile e localizzata alla
  lingua.
- Non toccare il cap `DIVERSITA_SAGA_MAX`: continua a servire, perché il pre-merge unisce i *semi*, non i
  *titoli* della riga.
- Non allargare il pre-merge alle `DIR` (registi): un regista con 10 film non è una saga, e sulle righe reali
  nessuna ha più di 2 titoli per regista.

## Come si verifica

1. Sul profilo reale: le **due righe Avatar diventano una** (o spariscono in favore di una riga sola con
   entrambi i capitoli come membri). La riga `Gangster & Criminalità` non deve cambiare.
2. Sul banco v2: `n_shelves` non deve aumentare; `recall_320` non sotto −0,3 pp; `saga_max_p90` invariato.
3. Un test unitario: 4 semi `{A, B, C, D}` con affinità 0,30 / 0,29 / 0,18 e `COLL(A) = COLL(B)` → un solo
   cluster `{A, B}` più `{C}`, `{D}` se `C` e `D` non hanno collezione; e un test che una collezione da 30
   semi viene splittata da `CLUSTERING_STAPLE_MAX_SEMI`.

---

## Riferimento

Non è del Senior: nasce dall'osservazione del proprietario (E08 in `.scratch/grafo-v2/esperimenti.md`). Il
Senior aveva previsto il problema opposto (§0.6 e il cap anti-monopolio), non questo.
