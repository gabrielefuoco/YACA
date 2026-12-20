"""parametri.py — GLI IPERPARAMETRI DEL MECCANISMO, in un posto solo.

Perche' esiste. In una sessione di lavoro si prendono decine di decisioni numeriche, e senza un posto
dove vivono succede questo: la prossima volta non si sa piu' **quali sono scelte di prodotto, quali
sono misurate, e quali sono state inventate di fretta**.

**La tabella qui sotto e' la fonte unica.** I nomi dei parametri nascono da lei (l'ultima riga del
modulo li pubblica come costanti), quindi non possono divergere: se un numero va cambiato, si cambia
qui e basta.

Tre stati, e sono la cosa piu' importante di questo file:

  · **MISURATO**   c'e' un arbitro che l'ha deciso. Non si tocca senza rifare la misura.
  · **DICHIARATO** scelta di prodotto. Si cambia con una decisione, non con un test.
  · **INVENTATO**  messo a mano senza misura. **E' la prima cosa da rivedere.**

    python graph/parametri.py          # stampa la tabella
"""
import os

# # nome, valore, stato, perche', dove
#
# ATTENZIONE, e questa nota sta qui perche' l'errore e' stato fatto TRE volte in una sera: **niente
# stringhe multi-riga dentro questa tabella**. Sono tuple: una stringa spezzata su due righe senza
# concatenazione esplicita e' un SyntaxError, e il file non si carica piu' — quindi non falliscono solo
# le descrizioni, falliscono TUTTI gli arbitri che importano di qui. Se serve piu' spazio, si usa la
# concatenazione implicita (stringhe adiacenti), come nella voce CATALOGHI_MIN_RIPETIZIONI.
# --- l'artefatto servito e la partizione (ticket 22: bolle come vista sul canone esteso)
# Per servire il canone esteso basta mettere qui l'artefatto nuovo (es. la V23 a 76.497 nodi): la
# partizione viene estesa da sola al caricamento, con gli ID delle 3.497 bolle intatti.
TRIANGOLO = "bolle-eterogeneo-V10-p1.0-triangolo.npz"
PARTIZIONE = "bolle-eterogeneo-subvoti.npy"

SCHEDA = [
    # NOTA: ogni stringa sta su UNA riga, o e' concatenata con stringhe adiacenti. Vedi l'avviso in testa.
    # ---------------------------------------------------------------- diffusione
    ("POTA_PER_RIGA", 16, "MISURATO",
     "Archi tenuti per ogni titolo. Tiene il 12% degli archi, costa 8,7x meno, e RAFFORZA i legami "
     "forti invece di perderli: la massa che resta sui compagni di saga sale da 26,6% a 47,8%, contro "
     "lo 0,011% di un titolo qualunque. Sotto il top-16 un arco non porta massa misurabile: e' la "
     "soglia che decide se un legame esiste per la camminata.",
     "measure/diffusione.py"),
    ("ALPHA", 0.60, "MISURATO",
     "Il restart: quanta luce torna ai titoli di partenza ad ogni giro. Da 0,60 a 0,90 il guadagno sale "
     "di +8,5% (dentro il rumore) mentre la luce sprecata sui gia' visti va dal 65% al 91%, e il rango "
     "dei mondi nascosti ha il massimo proprio a 0,60. Il valore messo a intuito era 0,15: peggio "
     "(20,7x contro 29,3x).",
     "measure/alfa.py (120 utenti)"),
    ("ITER", 20, "NUMERICO",
     "Iterazioni di PageRank. A 20 la massa e' convergita: cambiarlo non muove niente di misurabile.",
     "tutti gli arbitri della diffusione"),
    ("PPR_TOL", 1e-5, "DICHIARATO",
     "Tolleranza L1 di convergenza per il PageRank personalizzato (early stopping). A 1e-5 il top-60 "
     "restituito sui 10 profili di riferimento e' identico al 100% rispetto alle 20 iterazioni fisse, "
     "con una media di ~10,4 iterazioni anziche' 20.",
     "camminata.ppr / Engine.raccomanda_multi"),
    ("PPR_THREADS", 8, "MISURATO",
     "Thread del prodotto sparso-denso `TrT @ R` in `ppr_multi` (ticket 37). Le righe della "
     "matrice sono partizionate in blocchi CSR: ogni thread legge solo il suo blocco e scrive le "
     "sue righe di uscita. Misurato sul banco (matvec singolo, macchina scarica): B=1 6,6 -> 2,1 "
     "ms (3,1x), B=5 25,8 -> 6,0 ms (4,3x), B=9 29,7 -> 7,7 ms (3,9x), B=26 65 -> 18 ms (3,6x) "
     "con 8 thread; risultato identico bit per bit. `.scratch/tema-prima/bench_rows_g9.py`.",
     "ticket 37, giro 9"),
    ("PPR_THREADS_MIN_B", 1, "MISURATO",
     "Sotto quante colonne PPR il prodotto resta a un thread (ticket 37). Con la partizione per "
     "righe il guadagno c'e' anche a B=1 (la matrice e' gia' letta a blocchi), quindi la soglia "
     "e' 1: si va sequenziali solo su matrici piccole (`nnz < 100.000`, usate dai test).",
     "ticket 37, giro 9"),
    ("SOGLIA_PORTAFOGLIO", None, "DICHIARATO ASSENTE",
     "NON esiste una soglia per dire quali mondi sono «accesi». Una storia CASUALE della stessa "
     "lunghezza ne accende PIU' di una vera, a ogni soglia (0,9x costante): «quanti mondi si accendono» "
     "misura la lunghezza della storia, non il gusto. Il numero di liste lo decide chi invoca.",
     "measure/soglia.py"),

    # ---------------------------------------------------------------- semi
    ("PESO_FILM_MAX", 3.0, "DICHIARATO",
     "Tetto del peso di un film (sul numero di ri-visioni): «i plays vanno limitati». La misura che lo "
     "sostiene e' l'EQUILIBRIO, non il lift: con il cap a 20, a un utente di soli film le serie "
     "prendevano il 67% del peso del seme (fino all'85%); con la specifica, il 31%.",
     "measure/equilibrio.py (253 utenti)"),
    ("PESO_TIPO", {"loved": 3.0, "liked": 2.0, "library": 1.0, "watched": 1.0}, "DICHIARATO",
     "IL MOLTIPLICATORE DEL TIPO DI SEGNALE. Fino a ieri il motore conosceva UN SOLO tipo — «visto», "
     "pesato con le ri-visioni — e buttava via i segnali espliciti, che sono i piu' forti: un «love» e' "
     "l'utente che DICE una cosa, non che la fa. Il prodotto ne distingue quattro "
     "(SEED_SIGNAL_LIMITS = loved, liked, watched, library) e li usa gia'. "
     "Ticket 02 porta library a 1.0: una lista di desideri non e' un gusto, e non deve pesare piu' di "
     "un film visto. Inoltre i titoli in watchlist entrano nei visti e vengono esclusi dall'output "
     "salvo ripescaggio controllato (max 2 per riga, r_indotta top 15% e VAVE >= 7.0).",
     "graph/camminata.py + parametri.py"),
    ("PESO_LIBRARY", 0.5, "DICHIARATO",
     "Peso base dei semi in sola watchlist (`library`, Ticket 09 / §D.15): dimezzato rispetto a "
     "un titolo visto (1,0) perche' «una lista di desideri non e' un gusto».",
     "services/graph/interessi.py"),
    ("WATCHLIST_QUOTA_MAX", 0.25, "DICHIARATO",
     "Tetto massimo della quota di massa `library` dentro ogni cluster che contiene almeno un "
     "seme in {loved, liked, watched} (Ticket 09 / §D.15). I cluster 100% library non vengono scalati.",
     "services/graph/interessi.py"),
    ("WATCHLIST_RIGHE_MAX", 3, "DICHIARATO",
     "Tetto assoluto massimo di righe 100% `library` (solo_watchlist) servite per profilo: "
     "una libreria da 150 titoli non deve sommergere la home.",
     "services/graph/interessi.py"),
    ("WATCHLIST_QUOTA_RIGHE_MAX", 0.40, "DICHIARATO",
     "Tetto relativo massimo (<= 40%) di righe 100% `library` sul totale delle righe servite "
     "(quando esistono righe da cronologia).",
     "services/graph/interessi.py"),
    ("WATCHLIST_RANGO_MOLTIPLICATORE", 0.75, "DICHIARATO",
     "Moltiplicatore applicato a U(r) nell'ordinamento Utility-MMR per le righe 100% `library`, "
     "cosi' finiscono naturalmente dopo gli interessi provati da cronologia.",
     "services/graph/interessi.py"),
    ("RIPESCAGGIO_MAX", 2, "DICHIARATO",
     "Massimo numero di titoli in watchlist ripescabili per riga hero (Ticket 02).",
     "motore.py"),
    ("RIPESCAGGIO_TOP_PCT", 0.15, "DICHIARATO",
     "Percentile minimo di r_indotta rispetto ai candidati non visti per il ripescaggio watchlist (Ticket 02).",
     "motore.py"),
    ("RIPESCAGGIO_VAVE_MIN", 7.0, "DICHIARATO",
     "Voto medio minimo TMDB per il ripescaggio di un titolo dalla watchlist (Ticket 02).",
     "motore.py"),
    ("PESO_SERIE_BASE", 1.0, "DICHIARATO",
     "Il peso minimo di una serie. Insieme a PESO_SERIE_FASCIA definisce «una serie di 100 episodi "
     "deve valere come 2/3 film, non come 100».", "measure/pesi.py"),
    ("PESO_SERIE_FASCIA", 2.0, "DICHIARATO",
     "Quanto aggiunge la frazione di episodi visti: peso = 1 + 2 x frazione. Le PUNTATE non contano "
     "mai come play: contano come QUANTO della serie hai visto. Intervallo risultante: [1, 3]. Su storia "
     "corta il titolo piu' pesante prende il 5,2% del seme, contro il 20,8% di min(plays,20).",
     "measure/equilibrio.py"),
    ("NIENTE_RECENZA", True, "MISURATO E RIMOSSO",
     "La recenza NON entra come peso: `recenza x ri-visioni` fa identico a `plays` da solo (18,12x "
     "contro 18,17x). Non reintrodurla senza una misura nuova.",
     "measure/pesi.py"),
    ("NIENTE_RANGO", True, "MISURATO E RIMOSSO",
     "Il decadimento di rango (1/i, 1/log) e' PEGGIO di non far niente: 15,9x e 11,2x contro 18,2x. "
     "Era la proposta del todo/8.", "measure/pesi.py"),
    ("NIENTE_BOOST", True, "MISURATO E RIMOSSO",
     "Il boost ai recenti (+10%, +20%, +50% sugli ultimi 5-10) e' VUOTO: 17,85 -> 17,9-18,1. La recenza "
     "conta come SELEZIONE, non come peso: i soli ultimi 15 fanno 47,5x perche' buttano via il resto.",
     "measure/pesi.py"),
    ("FREDDO_SOTTO", 3, "DICHIARATO",
     "Sotto quanti titoli il profilo e' «freddo» e serve il seme dai cataloghi. La misura dice che il "
     "segnale c'e' gia' da UN titolo (36,9x contro lo 0,6x di un titolo a caso), ma il proprietario "
     "sceglie piu' prudenza.", "measure/freddo.py"),

    # ---------------------------------------------------------------- semi dai cataloghi (i piu' deboli)
    ("CATALOGHI_MIN_RIPETIZIONI", 2, "MISURATO VUOTO, PER PROGETTO",
     "«Titoli presenti in piu' di un catalogo». Misurato sulla famiglia «Registi» (11 cataloghi, "
     "measure/cataloghi.py): 0 titoli su 220 in piu' di uno, sovrapposizione mediana fra coppie 0. "
     "NOTA DEL PROPRIETARIO: la disgiunzione e' il risultato di un suo lavoro di CURATELA — i cataloghi "
     "sono disgiunti apposta. Quindi la prima strada e' vuota PER PROGETTO, e i top 2-3 di ogni catalogo "
     "non sono un ripiego qualunque: sono semi CURATI, scelti da una persona. Le altre famiglie "
     "(genere, marca) non si valutano: deciso cosi'.",
     "measure/cataloghi.py"),
    ("CATALOGHI_QUANTI", 10, "INVENTATO",
     "Quanti titoli prendere dai cataloghi attivi come seme sintetico.", "da costruire"),
    ("CATALOGHI_TOP_PER_CATALOGO", 3, "INVENTATO",
     "La ricaduta quando non ci sono titoli ripetuti: i primi 2-3 di ogni catalogo.", "da costruire"),

    # ---------------------------------------------------------------- liste
    ("IL_TUO_MONDO_MIN_TITOLI", 50, "DICHIARATO",
     "Obiettivo minimo di titoli per la riga «il tuo mondo» (Ticket 40). "
     "La riga non sceglie un mondo solo: accumula dal mondo del profilo in poi, "
     "in ordine di attivazione modulata, finche' non raggiunge almeno questo numero "
     "di titoli non visti (o i mondi finiscono). I mondi successivi al primo devono "
     "avere almeno MIN_TITOLI_MONDO titoli non visti.",
     "services/graph/motore.py"),
    ("IL_TUO_MONDO_MASSA_TARGET", 0.80, "DICHIARATO",
     "Quota minima di massa delle bolle accese coperte per il bacino di «il tuo mondo» (Ticket 03).",
     "services/graph/motore.py"),
    ("IL_TUO_MONDO_MIN_CANDIDATI", 250, "DICHIARATO",
     "Minimo di candidati grezzi prima di chiudere la selezione delle bolle K del bacino (Ticket 03).",
     "services/graph/motore.py"),
    ("IL_TUO_MONDO_VICINI_PER_BOLLA", 3, "DICHIARATO",
     "Primi vicini inclusi per ciascuna delle K bolle accese nel bacino appiattito (Ticket 03).",
     "services/graph/motore.py"),
    ("PAVIMENTO_VAVE_MIN", 6.4, "DICHIARATO",
     "Voto medio minimo TMDB richiesto dal pavimento di qualita' (Ticket 03).",
     "services/graph/motore.py"),
    ("PAVIMENTO_VOT_MIN", 150, "DICHIARATO",
     "Soglia minima assoluta di voti TMDB per il pavimento di qualita' (Ticket 03).",
     "services/graph/motore.py"),
    ("PAVIMENTO_VOT_FATTORE_CANONE", 0.08, "DICHIARATO",
     "Moltiplicatore adattivo della mediana voti della storia utente: max(150, 0.08 * canone) (Ticket 03).",
     "services/graph/motore.py"),
    ("ULTIME_VISIONI_MIN_SEMI", 3, "DICHIARATO",
     "Quanti semi recenti servono perche' esista la riga «sul filo delle tue ultime visioni» (Ticket 07). "
     "Sotto questa soglia la riga NON sparisce in silenzio: si dichiara vuota, col motivo e il numero di "
     "semi recenti. La recenza vale come SELEZIONE, non come peso: vedi NIENTE_RECENZA e NIENTE_BOOST, "
     "entrambi misurati.",
     "services/graph/motore.py"),
    ("ULTIME_VISIONI_BOLLE_MAX", 4, "DICHIARATO",
     "Tetto di bolle-seme nel bacino della seconda camminata (Ticket 07). Il ticket dice «top 3-4 bolle "
     "accese da quella diffusione»: il bacino appiattito del Ticket 03 si ferma qui invece di allargarsi "
     "fino alla massa target, perche' una riga che segue le ultime visioni deve restare stretta.",
     "services/graph/motore.py"),
    ("MICRO_CLUSTER_MAX", 3, "DICHIARATO",
     "Quante righe di micro-cluster al massimo, in ordine di peso del filone (Ticket 08). Il ticket "
     "ammetteva 2 o 3: si sceglie 3, perche' con due sole righe il terzo filone di un profilo a tre "
     "interessi verrebbe schiacciato di nuovo, che e' il difetto che questa riga cura.",
     "services/graph/motore.py"),
    ("MICRO_CLUSTER_MIN_SEMI", 3, "DICHIARATO",
     "Soglia minima di semi per tenere un filone come micro-cluster (Ticket 08): sotto i 3 semi un "
     "filone non e' una tendenza, e la sua diffusione non ha massa.",
     "services/graph/motore.py"),
    ("MICRO_CLUSTER_MIN_PESO", 0.10, "DICHIARATO",
     "Alternativa alla soglia di semi: un filone si tiene se pesa almeno il 10% del peso totale dei "
     "semi (Ticket 08). Serve a non perdere un filone di pochi titoli ma molto forti (loved).",
     "services/graph/motore.py"),
    ("MICRO_CLUSTER_SEMI_PARLANTI", 2, "DICHIARATO",
     "Quanti titoli-seme porta il titolo parlante di un micro-cluster (Ticket 08): «Perché hai amato X e Y». "
     "Due, perche' un terzo nome trasforma la spiegazione in un elenco; se il filone ha un solo seme, ne "
     "porta uno.",
     "services/graph/motore.py"),
    ("SPECIFICITA", {"uscite_nuove": 10, "nicchia_di_qualita": 20, "classici_imperdibili": 30,
                     "punti_incontro": 40, "ultime_visioni": 50, "micro_cluster": 60,
                     "un_passo_fuori": 70, "il_tuo_mondo": 80, "mondo": 90}, "DICHIARATO",
     "L'ORDINE DEL WATERFALL (Ticket 11): piu' basso = piu' specifico, quindi pesca per primo. E' un "
     "dato e non l'ordine accidentale del codice, e sta qui perche' cambiarlo cambia le liste servite: "
     "l'impronta della ricetta deve accorgersene.",
     "services/graph/motore.py"),
    ("SPECIFICITA_DEFAULT", 999, "DICHIARATO",
     "La specificita' di una famiglia di riga che non e' in tabella (Ticket 11): finisce ultima, e il "
     "motore lo dichiara nei log invece di lasciarla scivolare in silenzio.",
     "services/graph/motore.py"),
    ("WATERFALL_SOVRAPPOSIZIONE_MICRO", 1, "DICHIARATO",
     "Quante sovrapposizioni al massimo sono ammesse fra «il tuo mondo» e i micro-cluster nel waterfall "
     "(Ticket 11). Una soltanto, e solo in quella direzione: il titolo migliore del mondo intero non deve "
     "sparire dalla home perche' un filone l'ha preso prima — ma due sarebbero un doppione.",
     "services/graph/motore.py"),
    ("PUNTI_INCONTRO_VAVE_MIN", 6.8, "DICHIARATO",
     "Pavimento di voto medio per i «punti d'incontro» fra due filoni (Ticket 09), piu' alto di quello "
     "generale (6,4): un ponte e' un titolo che deve reggere in DUE mondi, non in uno. Al di sotto non "
     "si scende per riempire la riga.",
     "services/graph/motore.py"),
    ("MICRO_CLUSTER_BOLLE_MAX", 4, "DICHIARATO",
     "Tetto di bolle-seme nel bacino di un micro-cluster (Ticket 08): una riga di filone deve restare "
     "stretta, come quella delle ultime visioni, e non allargarsi fino alla massa target.",
     "services/graph/motore.py"),
    ("BAYESIAN_M", 300.0, "DICHIARATO",
     "Parametro m di confidenza (voti minimi) per la formula bayesiana dei voti (Ticket 03, da src/config.js).",
     "services/graph/motore.py"),
    ("BAYESIAN_C", 6.5, "DICHIARATO",
     "Parametro C (voto a priori) per la formula bayesiana dei voti (Ticket 03, da src/config.js).",
     "services/graph/motore.py"),
    ("RANKING_BAYES_BASE", 7.0, "DICHIARATO",
     "Denominatore di normalizzazione per il ranking combinato: score = r * (bayes / 7.0) ** 1.5 (Ticket 03).",
     "services/graph/motore.py"),
    ("RANKING_BAYES_EXP", 1.5, "DICHIARATO",
     "Esponente di modulazione della qualita' nel ranking combinato (Ticket 03).",
     "services/graph/motore.py"),
    ("RARITA_GAMMA", 0.30, "DICHIARATO (da rimisurare sul banco)",
     "Esponente della rarita' corretta per eta' nel punteggio: score = r * SI_age(i)**gamma * Q(i)**delta. "
     "SI_age e' 0,35 + 0,65 * sigmoid(-z_pop / 2) sullo z-score di log1p(VOT) dentro la coorte d'eta' "
     "(separata per medium), cosi' i titoli recenti non vengono scambiati per nicchia (Ticket 06). "
     "Con vote_count grezzo (SI) il banco aveva misurato 0,50 (recall 21,93% vs 22,29% a gamma 0, "
     "banco_scaffali2.py); passando a SI_age il valore e' impostato a 0,30 (intervallo [0,25; 0,35] "
     "indicato dal Senior) e va rimisurato sul banco con IC 95%.",
     "services/graph/runtime/engine.py (da rimisurare sul banco)"),
    ("RARITA_QUALITA_DELTA", 1.0, "MISURATO",
     "Esponente del termine di qualita' bayesiano gia' dichiarato (BAYESIAN_M/C, RANKING_BAYES_BASE/EXP): "
     "Q(i) = clip((bayes_i - 5,5) / 1,5, 0,25, 1,0) ** 1,5 (asimmetrico, Ticket 06: nessun boost "
     "sopra 7,0, penalizzazione netta sotto 6,2). Serve perche' la rarita' da sola non distingue "
     "'poco votato perche' nuovo' da 'poco votato perche' brutto'. "
     "Griglia misurata (gamma, delta) -> recall@20 / quota top-5% / mediana VAVE del servito: "
     "(0;0) 3,12% / 57% / 7,70 · (0,75;0) 2,96% / 41% / 7,58 · (0,75;1) 3,23% / 51% / 7,90 · "
     "(1;1) 3,17% / 46% / 7,90. Il recall pesato per rarita' passa da 2,94% (base) a 3,09%.",
     "banco: 100 utenti Trakt, banco4.py"),
    ("CALIBRAZIONE_PESO", 0.25, "DICHIARATO",
     "Peso lambda della divergenza di Jensen-Shannon nella Calibrated Popularity (Steck 2018, "
     "Ticket 06): seleziona greedy massimizzando (1 - lambda) * rel_norm - lambda * JS(p*_u || q). "
     "A 0 e' no-op esatto; 0,25 e' il punto di partenza da verificare sul banco.",
     "services/graph/runtime/engine.py"),
    ("CALIBRAZIONE_GATE", 80, "DICHIARATO",
     "Numero massimo di candidati in testa per punteggio su cui opera il re-ranking calibrato per "
     "utente (Ticket 06): la calibrazione non puo' importare titoli fuori tema da oltre la top-80.",
     "services/graph/runtime/engine.py"),
    ("CALIBRAZIONE_SHIFT_TESTA", -0.10, "DICHIARATO",
     "Spostamento target sulla quota 'testa' (top 5% del catalogo) rispetto alla distribuzione "
     "empirica dell'utente p_u(f) verso mezzo+coda (Ticket 06): -0,10 spinge leggermente verso "
     "la scoperta senza distruggere la rilevanza.",
     "services/graph/runtime/engine.py"),
    ("CALIBRAZIONE_DIRICHLET_K", 5, "DICHIARATO",
     "Pseudo-conteggio kappa dello smoothing di Dirichlet verso il prior del medium nella stima "
     "di p_u(f) dai semi dell'utente (Ticket 06): evita stime estreme su profili o cluster corti.",
     "services/graph/runtime/engine.py"),
    ("DIVERSITA_SLOT_MAX", 20, "DICHIARATO",
     "Numero di slot di testa di una riga del grafo a cui si applicano i cap anti-monopolio (Ticket 04). "
     "Applicato in interessi.py DOPO la camminata: fino a ieri il consumatore era motore.py (ora in "
     "_archivio-v10), quindi nel percorso V46 servito i cap erano DICHIARATI E INERTI.",
     "services/graph/interessi.py"),
    ("DIVERSITA_SAGA_MAX", 1, "DICHIARATO",
     "Massimo numero di titoli per singola collection_id TMDB nei primi slot di una riga (Ticket 04). "
     "Misurato sul banco (100 utenti): senza cap il p90 dei titoli della stessa saga nei primi 20 e' 4 e il "
     "massimo 7 (sette Harry Potter di fila in una riga reale); con il cap sono 1 e 1. Costo: recall@20 "
     "3,58 -> 3,55% sui film, 3,12 -> 3,00% su tutto il canone.",
     "services/graph/interessi.py"),
    ("DIVERSITA_REGISTA_MAX", 2, "DICHIARATO (misurato quasi inerte)",
     "Massimo numero di titoli per singolo regista nei primi slot di una riga (Ticket 04). "
     "MISURATO il 09/12/2026 sulle 7 righe del profilo reale: **nessuna riga contiene piu' di 2 titoli "
     "dello stesso regista**, quindi il cap non scatta mai. Non e' un campo vuoto — `DIR` e' popolato per "
     "69.791 titoli su 76.497 (91,2%, 28.371 registi distinti) ed e' corretto (Oppenheimer, Interstellar, "
     "Dunkirk, Inception, TDKR puntano tutti a 525, Nolan): e' la COMPOSIZIONE delle righe a non creare "
     "monopoli di regista, perche' una riga nasce dall'unione di piu' semi. Il cap resta come guardia a "
     "costo zero, ma la protezione vera la fa `DIVERSITA_SAGA_MAX` (COLL e' presente solo sull'11,9% dei "
     "titoli, ma quando c'e' e' denso: 3.880 id su 9.116 titoli, e li' il cap porta il massimo da 20 a 2).",
     "services/graph/interessi.py"),
    ("PROFILO_PESO", 0.0, "MISURATO (il banco lo spegne)",
     "Quanta parte del punteggio di OGNI riga viene dalla camminata del PROFILO INTERO (tutti i semi, "
     "anche quelli che non hanno formato un cluster servito, e anche quelli dell'altro medium) invece che "
     "dal solo cluster che genera la riga. "
     "MISURATO col banco degli scaffali (100 utenti, split 70/30, per medium, 320 posti per utente) e il "
     "verdetto e' NEGATIVO: alzarlo COSTA recall e rende il servito PIU' popolare, non meno. "
     "p = 0,00 -> recall 20,67% · slot-testa 34%; p = 0,15 -> 20,47% · 35%; p = 0,30 -> 20,18% · 36%. "
     "La ragione e' quella che aveva gia' bocciato la normalizzazione per l'utente medio: la massa del "
     "profilo e' concentrata sul nucleo popolare, e mescolarla spinge verso quel nucleo. "
     "La leva resta nel codice (con PROFILO_GATE) perche' e' il canale del CROSS-MEDIUM, ma il valore "
     "servito e' 0. Il requisito «nessun seme va buttato» lo soddisfa la PASSATA RESIDUA, che a livello "
     "di banco VALE: 19,06% -> 20,67% di recall e 11,2 -> 13,4 righe servite (a densita' marginale piu' "
     "bassa, 36% di quella media: e' il prezzo di un ripiego).",
     "services/graph/interessi.py + runtime/engine.py + banco_scaffali.py"),
    ("PROFILO_GATE", 200, "DICHIARATO (da misurare)",
     "Quanti candidati di una riga il profilo puo' RIORDINARE. Il contributo del profilo non e' una "
     "somma di masse ma un riordino gated dentro il bacino che il cluster gia' propone: senza gate la "
     "somma lineare importava titoli da fuori l'interesse (misurato: nella riga «Animazione d'autore» "
     "entravano «Bac Nord» e «French Connection», 3 titoli nuovi su 13 al 10% e 17 su 24 al 30%). "
     "Con 200 il profilo ha spazio per spostare l'ordine, non per sostituire la riga. 0 = nessun gate "
     "(somma su tutto il catalogo, sconsigliato).",
     "services/graph/runtime/engine.py"),
    ("DIVERSITA_CANDIDATI_EXTRA", 40, "DICHIARATO",
     "Quanti candidati in piu' chiede la camminata quando i cap anti-monopolio sono attivi: senza margine "
     "il cap scarta titoli e la riga esce corta, che e' peggio del monopolio. La riga servita resta di "
     "`cap` titoli: il margine serve solo a riempire gli slot che il cap ha liberato.",
     "services/graph/interessi.py"),
    # RIMOSSO (v3-05, 10/12/2026): RESIDUI_FLOOR, RESIDUI_JACCARD_ACCORPA, RESIDUI_MAX_RIGHE.
    # RESIDUI_JACCARD_ACCORPA era gia' morto (sostituito da ACCORPA_RBO_*).
    # Ablazione banco v2 (UTENTI=20, 40 casi, gamma=0.30, cal_peso=0.25): delta ndcg_2d
    # (RESIDUI=0 vs default=6) = -0.0010 sul profilo pieno e -0.0029 sul profilo corto
    # (entrambi dentro la soglia di rumore |delta| < 0.005); i segnali forti isolati
    # sono gia' coperti dalle mini-righe (`MINIRIGHE_*`).
    ("MINIRIGHE_MAX", 3, "DICHIARATO",
     "Tetto di mini-righe dedicate per semi `loved` o `liked` isolati (Ticket 04a): vanno in coda "
     "all'ordinamento e dentro il budget `n`, senza contare i semi in `semi_coperti` come interessi. "
     "Un isolato `library` o `watched` non genera mini-riga (una lista di desideri non e' un gusto).",
     "services/graph/interessi.py"),
    ("MINIRIGHE_CAP", 20, "DICHIARATO",
     "Numero massimo di titoli serviti da una mini-riga per seme isolato `loved`/`liked` (Ticket 04a): "
     "20 invece di 60 perche' e' una riga dedicata a un singolo titolo forte, non un intero cluster.",
     "services/graph/interessi.py"),
    ("CANONE_METADATI_VERSIONE", 2, "DICHIARATO",
     "Versione del formato metadati-canone.npz (1: base con VOT, VAVE, POP, ANNO, NEP, COZY, IMP; "
     "2: aggiunti array per-titolo COLL e DIR per anti-monopolio saga e regista, Ticket 18).",
     "services/graph/canon.py"),
    ("TASSONOMIA_MIN_MEMBRI", 2, "DICHIARATO",
     "Sotto questo numero di membri un cluster NON riceve un nome dalla Regola 2 (tassonomia). "
     "Con il vecchio maggioritario (>= 50%) serviva 3 per bloccare falsi positivi su 2 semi come "
     "{Robin Hood, Alex Cross} -> «Docufiction true crime» e {HotD, Wonder Man} -> «Sitcom animate». "
     "Con il test binomiale calibrato del Ticket 07 (§E.16), su 2 membri 1/2 e' respinto dal test "
     "statistico (p_val >> alpha/N) e il valore torna a 2 per recuperare coppie coese come "
     "{Flow, Il robot selvaggio}.",
     "services/graph/tassonomia.py"),
    ("NAMING_MAX_CHARS", 32, "DICHIARATO",
     "Lunghezza massima del nome di una riga (E40): il nome composto \"A · B\" si usa solo se "
     "ci sta tutto, altrimenti resta la sola etichetta migliore. Oltre i 32 caratteri il nome "
     "viene troncato dall'UI di Stremio.",
     "services/graph/etichette_kw.py"),
    ("NAMING_SEPARATORE", " · ", "DICHIARATO",
     "Il separatore unico dei nomi composti. Prima convivevano `·`, `&` e `/` nella stessa home: "
     "`Dal fumetto · Supereroi` accanto a `Western contemporaneo & Frontiera`. Lo stile e' uno solo, "
     "e il composto si costruisce solo con questo.",
     "revisione del naming, 13/12/2026"),
    ("NAMING_VICINE_PREFISSO", 0, "DICHIARATO",
     "Quanti caratteri iniziali di una parola si confrontano in `etichette_troppo_vicine`: 0 = "
     "parola INTERA (default dal ticket 12). Con 6 (il vecchio numero magico) il confronto "
     "bloccava 185 coppie di etichette su 64.620, fra cui «Mitologia giapponese · Mitologia "
     "greca» e «Viaggi nel tempo · Viaggi spaziali»: informazione vera buttata via.",
     "services/graph/etichette_kw.py"),
    ("NAMING_VICINE_MIN_LEN", 4, "DICHIARATO",
     "Sotto questa lunghezza una parola non identifica niente («di», «e», «il») e non entra nel "
     "confronto di `etichette_troppo_vicine`.",
     "services/graph/etichette_kw.py"),
    ("NAMING_SAGA_PREFISSO", "", "DICHIARATO",
     "Prefisso dei nomi di saga (`nomina_da_saga`). Vuoto = il nome SECCO del franchise («Saw»), "
     "che e' l'unico caso in cui il nome e' un FATTO (la collezione TMDB) e sta sempre dentro i 32 "
     "caratteri. Con «Altri come » (la forma del giro 1) 15 righe su 15 si chiamavano come "
     "l'astensione e 5 su 15 sfondavano `NAMING_MAX_CHARS` («Altri come Il ritorno dei morti "
     "viventi» = 39).",
     "decisione del proprietario, 14/12/2026"),
    ("SAGA_QUOTA_SEMI", 0.60, "DICHIARATO",
     "Quota minima dei SEMI del cluster che devono stare nella stessa collezione TMDB perche' la "
     "riga sia 'quel franchise'. La copertura in testa non puo' essere il criterio: il cap "
     "anti-saga (`DIVERSITA_SAGA_MAX = 1` sui primi 20 slot) lascia per costruzione un solo titolo "
     "per saga in testa, quindi ogni riga misura 1/8. Misurato sul profilo reale: le righe Saw "
     "(3/3 semi, 2 titoli Saw in testa) e Maze Runner non hanno nemmeno un titolo della collezione "
     "in testa, mentre la riga di commedie con semi My Spy 1 e 2 non ne ha nessuno.",
     "profilo reale, 13/12/2026"),
    ("SAGA_SEMI_MIN", 2, "DICHIARATO",
     "Numero minimo di SEMI nella stessa collezione TMDB. Serve l'evidenza da entrambe le fonti: "
     "la saga si vede nella riga E appartiene al profilo. Con i soli semi, `My Spy` avrebbe "
     "ribattezzato una riga che parla di commedie d'azione.",
     "revisione del naming, 13/12/2026"),
    ("SAGA_MIN_CHARS", 3, "DICHIARATO",
     "Lunghezza minima del nome di saga ricavato dalla testa comune dei titoli. Sotto i 3 caratteri "
     "la testa comune e' un articolo o un frammento e non e' un nome.",
     "revisione del naming, 13/12/2026"),
    ("SAGA_RIGA_MIN_TITOLI", 6, "DICHIARATO",
     "Quanti titoli della collezione TMDB devono stare nella TESTA della riga (primi 12 slot) "
     "perche' la riga possa chiamarsi col nome del franchise (ticket 14). Il canone ha 3.894 "
     "collezioni con mediana 2 titoli: 4% ne ha 6 o piu'. Con la sola quota sui semi (60%) venti "
     "righe si chiamavano «Amityville» o «Nativity» sopra titoli che non erano della collezione, "
     "e i giudici in cieco le bocciavano all'89%. Il nome della saga e' un fatto: o la riga mostra "
     "la collezione, o non e' quella riga.",
     "banco 40 profili + profilo reale, 15/12/2026"),
    ("FORMATO_PREFISSO_QUOTA", 0.80, "DICHIARATO",
     "Quota dei titoli in testa che devono condividere il FORMATO (anime) perche' il nome lo "
     "porti come prefisso `Anime · <Tema>` (ticket 16). Il formato non compete piu' con il "
     "contenuto: `anime` ha idf 2,97 ed e' in 5/5 dei titoli di ogni riga anime, quindi batteva "
     "sempre un tema specifico (`dark fantasy`, idf 6,00, 2/5). Era il 22,8% dei nomi del banco.",
     "banco 40 profili + profilo reale, 15/12/2026"),
    ("NAMING_PREFISSO_ANIME", "Anime", "DICHIARATO",
     "La parola del prefisso di formato: `Anime · Dark fantasy`. E' un parametro e non una stringa "
     "nel codice perche' il prefisso e' l'unica parte del nome che non viene dai dati.",
     "ticket 16 di `tema-prima`, 15/12/2026"),
    ("NAMING_LIFT_STRATO_MAX_GLOBALE", True, "MISURATO",
     "Il gate del lift usa il lift dello STRATO della riga con il valore GLOBALE come PAVIMENTO "
     "(max dei due): non toglie mai un nome che il gate globale promuoveva (ticket 25). MISURATO sul "
     "banco del giro 5 (545 righe con nome): il solo lift di strato a soglia 5,0 promuove 199 nomi "
     "su 323 — dentro gli strati anime i temi sono condivisi dal 10-40% del catalogo e il lift "
     "condizionato scende a 1-4 anche per un tema vero. Con il pavimento: 312 nomi, e i decenni "
     "restano fuori in tutti e quattro gli strati.",
     "banco 40 profili + profilo vero, giro 6"),
    # ---------------------------------------------------------------- il pool e la rotazione (27)
    ("POOL_BUDGET", 24, "DICHIARATO",
     "Tetto di righe del POOL VERIFICATO per (profilo, medium) (ticket 27): con 18-24 righe e 6 "
     "mostrate al giorno una riga rientra al massimo ogni 3-4 giorni. Se il pool e' piu' corto si "
     "dichiara: non si riempie con righe non confermate.",
     "ticket 27 di `tema-prima`, 15/12/2026"),
    ("POOL_BUDGET_MIN", 12, "DICHIARATO",
     "Sotto questo numero di righe verificate il pool e' CORTO: e' l'unico caso in cui entrano le "
     "viste dichiarate, che hanno un predicato oggettivo e non possono mai essere smentite (anno, "
     "voto, rarita').",
     "ticket 27 di `tema-prima`, 15/12/2026"),
    ("ACCORPA_RBO_HARD_POOL", 0.35, "DICHIARATO",
     "Soglia RBO@20 fra due righe del POOL (ticket 27): piu' stretta di `ACCORPA_RBO_HARD` (0,45) "
     "che governa la board di un giorno. Due righe che si sovrappongono oltre 0,35 sono la stessa "
     "riga con due nomi.",
     "ticket 27 di `tema-prima`, 15/12/2026"),
    ("POOL_MAX_CONDIVISI_TESTA5", 1, "DICHIARATO",
     "Quanti titoli possono essere CONDIVISI nei primi 5 fra due righe del pool (ticket 27): al "
     "massimo uno. Nella stessa giornata il vincolo e' 0.",
     "ticket 27 di `tema-prima`, 15/12/2026"),
    ("POOL_MAX_PER_PADRE", 2, "DICHIARATO",
     "Quante righe dello stesso concetto padre possono stare nel pool (ticket 27): due, e solo se "
     "qualificate su assi disgiunti (le faccette di un concetto saturo). Nella stessa giornata un "
     "concetto padre non si ripete mai.",
     "ticket 27 di `tema-prima`, 15/12/2026"),
    ("NAMING_VARIANTI_MAX", 3, "DICHIARATO",
     "Quante varianti di nome verificate porta ogni riga del pool (ticket 27, punto 3): 1-3, e "
     "TUTTE passano il cancello unico (>= 4/5) sulla testa attuale. Il rotatore sceglie la "
     "variante; nessuna variante non verificata puo' esistere.",
     "ticket 27 di `tema-prima`, 15/12/2026"),
    ("ROTATION_ENABLED", True, "DICHIARATO",
     "Interruttore della ROTAZIONE giornaliera del pool (ticket 27). Spento: si serve sempre la "
     "stessa vista (le prime `k` righe per utilita'). E' la leva di rollback se il pool non regge "
     "i 7 giorni senza collisioni.",
     "ticket 27 di `tema-prima`, 15/12/2026"),
    ("ROTATION_K_SHOW", 6, "DICHIARATO",
     "Quante righe del pool la board mostra in un giorno (ticket 27: 6+6, uno per medium).",
     "ticket 27 di `tema-prima`, 15/12/2026"),
    ("ROTATION_ANCORE", 2, "DICHIARATO",
     "Slot 1-2 della board: righe ANCORA, che ruotano lente (finestra di 3 giorni) cosi' l'utente "
     "non perde di colpo la riga che stava sfogliando ieri (ticket 27, punto 2).",
     "ticket 27 di `tema-prima`, 15/12/2026"),
    ("ROTATION_COOLDOWN_GIORNI", 4, "DICHIARATO",
     "Finestra del cooldown: una riga esposta negli ultimi `cooldown` giorni viene penalizzata "
     "nella scelta degli slot rotanti, e dopo non torna per 4 giorni (ticket 27).",
     "ticket 27 di `tema-prima`, 15/12/2026"),
    ("ROTATION_JITTER", 0.10, "DICHIARATO",
     "Ampiezza del jitter deterministico (hash di profilo+data+riga) nel punteggio degli slot "
     "rotanti (ticket 27): senza, la board sarebbe identica a se stessa a parita' di cooldown.",
     "ticket 27 di `tema-prima`, 15/12/2026"),
    ("ROTATION_ANIME_MAX", 2, "DICHIARATO",
     "Tetto di righe anime nella stessa giornata in modalita' generale (ticket 27): mai piu' di "
     "due righe «Anime · ...» nella stessa home.",
     "ticket 27 di `tema-prima`, 15/12/2026"),
    # ---------------------------------------------------------------- i concetti (ticket 26)
    ("CONCETTI_RIGHE", True, "DICHIARATO",
     "Accende la GENERAZIONE PER CONCETTO (ticket 26): i semi si proiettano sui concetti invece "
     "di essere partizionati dal Correlation Clustering. Un seme puo' alimentare due concetti "
     "ortogonali; la PPR proiettata garantisce che le due righe escano disgiunte. Spento: restano "
     "i soli cluster (e' la leva di rollback).",
     "ticket 26 di `tema-prima`, 15/12/2026"),
    ("CONCETTO_BACINO_MIN", 25, "DICHIARATO",
     "Quanti titoli del canone (nel medium) devono portare il concetto perche' il candidato nasca: "
     "sotto, la camminata non ha abbastanza titoli per riempire una riga di 5-16 e il gate la "
     "ucciderebbe comunque.",
     "ticket 26 di `tema-prima`, 15/12/2026"),
    ("CONCETTO_SEME_SOLO_LIFT", 6.0, "DICHIARATO",
     "Con UN SOLO seme il concetto genera un candidato solo se il seme e' `loved`/`liked` E il "
     "lift del concetto e' almeno 6,0: un seme debole non basta a fare una riga, un concetto raro "
     "si' (e' la regola del ticket 17/23 portata nel generatore per concetto).",
     "ticket 26 di `tema-prima`, 15/12/2026"),
    ("MASSA_PPR_MIN", 0.08, "DICHIARATO",
     "GATE DI MASSA della PPR proiettata (ticket 26): la massa di camminata LIBERA che cade dentro "
     "il concetto deve essere almeno l'8% di quella totale, altrimenti il candidato muore. E' la "
     "protezione contro l'over-filtering: una proiezione che trattiene poca massa sta forzando un "
     "nome che il grafo non sostiene.",
     "ticket 26 di `tema-prima`, 15/12/2026"),
    ("NOVITA_CONCETTO", 0.06, "DICHIARATO",
     "Quanto una riga nata da un CONCETTO conta come novita' nella selezione submodulare (ticket "
     "26). Il selettore misura la COPERTURA dei semi, e una riga di concetto riusa i semi di "
     "un'altra riga per costruzione: senza questo termine vale 0 di copertura e viene sempre "
     "scartata (misurato: 26 candidate -> 9 righe). 0,06 e' appena sopra `SELEZIONE_TAU_STOP` "
     "(0,04), quindi una riga di concetto passa lo stop se non collide (RBO) con quelle scelte.",
     "profilo 01 del banco, giro 6"),
    ("CONCETTO_CALIBRAZIONE_STIMA", 0.31, "MISURATO",
     "Fattore con cui lo yield estimator dei blueprint si allinea alle righe SERVITE (ticket 26, "
     "punto 4: «l'estimatore va calibrato, non solo scritto»). `_pass_prob` stima la probabilita' "
     "di passare il cancello; fra li' e la riga servita ci sono gate di massa, selettore "
     "submodulare e nomina. Su 6 profili x 2 medium l'atteso distinto e' 3,2x il servito: 1/3,2 = "
     "0,31. Il valore grezzo resta accanto a quello calibrato nel diagnostico.",
     ".scratch/tema-prima/yield_check.py, giro 6"),
    ("CONCETTI_QUOTA_CANDIDATI", 0.5, "DICHIARATO",
     "Quanto resta dei candidati-CLUSTER nella camminata batch quando i concetti sono accesi "
     "(ticket 26): il costo della PPR e' proporzionale al numero di colonne, e il budget e' 2,5 s "
     "per chiamata. Con 0,5: K_tax 32->16, K_perche 16->8, e i blueprint entrano nello stesso "
     "tetto di ~90 colonne che la chiamata paga con BLUEPRINT_MAX.",
     "profilo 05 del banco, giro 6"),
    ("FACCETTE_SEMI_MIN", 5, "DICHIARATO",
     "Sopra quanti semi del profilo un concetto e' SATURO e si specializza in faccette (epoca, "
     "tono) — ticket 26, punto 3. Sotto i 5 semi il concetto e' ancora una riga sola.",
     "ticket 26 di `tema-prima`, 15/12/2026"),
    ("FACCETTE_BACINO_MIN", 120, "DICHIARATO",
     "Bacino minimo nel canone perche' un concetto saturo possa dividersi in faccette: una "
     "faccetta su un bacino piccolo sarebbe una riga di 5 titoli con lo stesso nome del padre.",
     "ticket 26 di `tema-prima`, 15/12/2026"),
    ("BLUEPRINT_MAX", 32, "DICHIARATO",
     "Tetto di blueprint (concetti + faccette) pagati in UNA camminata PPR per chiamata (ticket "
     "26): il budget di latenza e' 2,5 s. I blueprint si ordinano per (probabilita' stimata di "
     "passare il cancello x log del peso dei semi), poi retention, poi id. ERA 64 -> 40 nel giro 7 "
     "(ticket 29, M6): la latenza del giro 6 era 3.040 ms, e i blueprint sono la voce di costo "
     "principale (~25-40 ms a colonna PPR). 40 non bastava (2.428 ms misurati sul banco): 32.",
     "ticket 29 di `tema-prima`, giro 7"),
    ("KW_BLUEPRINT_MAX", 32, "DICHIARATO",
     "TICKET 58 (G20) — tetto dei SOLI blueprint KEYWORD nel batch PPR, separato da "
     "`STRUTT_BLUEPRINT_MAX` (12): i due budget sono DISGIUNTI e il filtro di conflitto gira "
     "dentro ciascun gruppo, cosi' un concetto strutturale non puo' mai far uscire un blueprint "
     "keyword dal batch. Stesso valore del vecchio `BLUEPRINT_MAX` (32).",
     "ticket 58 di `tema-prima`, giro 20"),
    ("NAMING_LIFT_MIN", 5.0, "MISURATO",
     "Lift di quartiere minimo perche' un'etichetta possa NOMINARE una riga (ticket 22). Il lift e' "
     "P(un vicino porta k | il titolo porta k) / P(porta k), calcolato una volta sul grafo in "
     "`data/lift-etichette.json` da `upstream/lift-etichette.py`. Sotto soglia il tag e' "
     "INCIDENTALE: lo porta il titolo, non i suoi vicini (`new york city` 1,05x, `1970s` 1,63x, "
     "`anime` 2,56x). Scelto con lo sweep {3,4,5,6,8} su banco + profilo vero + audit, A PARITA\' DI "
     "TUTTO IL RESTO: 3 -> 740 righe e 91,1% · 4 -> 723 e 90,8% · 5 -> 720 e 91,0% · 6 -> 717 e "
     "90,8% · 8 -> 697 e 90,8% (sotto le 700: escluso). Fra 3 e 5 la precisione differisce di 0,1 "
     "punti (rumore), ma a 3 sparisce la riga di *Leon* (il concetto `neo-noir` viene scavalcato da "
     "un'etichetta incidentale che il lift basso lascia passare): il ticket 23 chiede che quella "
     "riga esista, e non si baratta un'accettazione con 6 righe servite. A 8 si perde `Neo-noir` "
     "(6,49x) per costruzione. Quindi 5.\n     ",
     "banco 40 profili + profilo vero, giro 5"),
    ("NAMING_LIFT_MIN_AMBIENTE", 15.0, "MISURATO",
     "Lift minimo per le etichette di AMBIENTAZIONE (decennio, citta', paese, epoca: "
     "`etichette_kw.ROLE_AMBIENTAZIONE`). Una data o un luogo non racconta la riga: e' il tag che "
     "TMDB mette per dove e quando il titolo e' ambientato, e i giudici in cieco lo bocciano "
     "(«Anni Quaranta» con *Norimberga 2025*, «Londra» con un film svedese). Il senior propone 3x "
     "la baseline, e 3x3=9 e' anche il numero che i dati sostengono: sotto 9 restano tutte le citta' "
     "(`New York` 1,05x, `Londra` 1,90x, `Parigi` 2,49x, `Washington` 10,5x — l'unica che passa e' "
     "`Madrid` 40x, che e' cinema spagnolo) e tutti i decenni (1,63-2,65x); sopra restano i "
     "paesi-epoca che sono generi veri (`Irlanda` 42x, `Joseon` 87x, `Età vittoriana` 43x, "
     "`Roma antica` 71x).",
     "banco 40 profili + profilo vero, giro 5"),
    ("TASSONOMIA_IDF_SEMI_SOLI", 6.5, "DICHIARATO",
     "IDF minimo della miglior keyword perche' una voce possa nominare la riga con la sola "
     "evidenza dei SEMI (e un titolo in testa). Con IDF 6,5 la parola compare in ~115 titoli su "
     "76.497 del canone: e' una parola rara, non un tema generico. Misurato: `Thriller di "
     "spionaggio` passa con `spy` (IDF 5,1) e non deve; `Western contemporaneo` passa con "
     "`western` (7,95) e deve.",
     "profilo reale, 13/12/2026"),
    ("TASSONOMIA_IDF_SINGOLA", 5.0, "DICHIARATO",
     "Una sola keyword basta a sostenere una voce tassonomica se e' molto specifica (IDF >= 5, "
     "cioe' rara nel canone). Prima ne servivano sempre due, e «Animazione per adulti» perdeva su "
     "una riga dove `adult animation` copriva 2 titoli su 8 con IDF 5,1: una parola sola, ma quella "
     "giusta.",
     "revisione del naming, 13/12/2026"),
    ("TASSONOMIA_COPERTURA_TITOLI_MIN", 0.25, "DICHIARATO",
     "Quota minima dei TITOLI SERVIITI che deve toccare una voce tassonomica perche' la sua evidenza "
     "dai titoli conti (2 su 8). Era `entry.min_confidence` (0,50): con 0,50 quasi nessuna voce "
     "passava dai soli titoli e il nome finiva per dipendere sempre dai semi, che sono quello che "
     "l'utente NON vede. Se la quota non e' raggiunta la voce puo' ancora vincere solo con i semi "
     "E almeno un titolo in testa, e la confidenza viene tappata a 0,70.",
     "revisione del naming, 13/12/2026"),
    ("NAMING_FALLBACK_MAX_CHARS", 48, "DICHIARATO",
     "Lunghezza massima del fallback «Perché hai visto …» / «Altri come …». Prima non aveva tetto: "
     "la riga Saw usciva con 76 caratteri. Si scende da 3 a 1 titolo finche' la frase ci sta.",
     "revisione del naming, 13/12/2026"),
    ("TASSONOMIA_ALPHA_FWER", 0.05, "DICHIARATO",
     "Livello FWER del test binomiale della Regola 2 prima della correzione di Bonferroni "
     "sul numero di voci della tassonomia (alpha / N, §E.16 / Ticket 07).",
     "services/graph/tassonomia.py"),
    ("TASSONOMIA_MARGINE_MIN", 1.20, "DICHIARATO",
     "Rapporto minimo score_1 / score_2 fra la prima e la seconda voce tassonomica significativa "
     "nella Regola 2 (§E.16 / Ticket 07): sotto questa soglia c'e' ambiguita' e si astiene.",
     "services/graph/tassonomia.py"),
    ("TASSONOMIA_CONF_MIN", 0.80, "DICHIARATO",
     "Confidenza calibrata minima (1 - p_val * N) per emettere un nome nella Regola 2 "
     "(§E.17 / Ticket 07): deriva dall'asimmetria di costo ~4:1 tra nome falso e fallback.",
     "services/graph/tassonomia.py"),
    ("MIN_TITOLI_MONDO", 5, "INVENTATO",
     "Quanti titoli non visti deve avere un mondo perche' valga come catalogo a se'. Nato dal motore: "
     "la selezione prendeva il mondo 3379 (4 titoli) e la sua lista ne mostrava UNO. Il primo mondo, "
     "quello del profilo, resta sempre anche se e' piccolo.",
     "graph/motore.py"),
    ("NICCHIA_POPOLARITA_MAX", 20.0, "DICHIARATO (del PRODOTTO)",
     "HIDDEN_GEMS_MAX_POPULARITY di src/engines/hybrid/dataFetchers.js. Usato invece di inventarne un "
     "secondo: se il prodotto cambia la sua soglia, questa segue.", "src/engines/hybrid/dataFetchers.js"),
    ("NICCHIA_VOTO_MIN", 7.0, "DICHIARATO",
     "Voto medio minimo per la nicchia di qualita'. Il 90° percentile del catalogo e' 7,3, quindi 7,0 e' "
     "gia' selettivo (6.734 titoli su 49.709 film). Scelto guardando la distribuzione: si puo' tarare.",
     "measure/liste.py"),
    ("NICCHIA_FATTORE_V_MONDO", 0.35, "DICHIARATO",
     "Fattore moltiplicativo per il tetto relativo dei voti della nicchia: min(0.35 * V_mondo, 2500) (Ticket 05).",
     "services/graph/motore.py"),
    ("NICCHIA_TETTO_VOT_MAX", 2500, "DICHIARATO",
     "Tetto massimo assoluto per i voti nella nicchia di qualita' (Ticket 05). Evita che per profili mainstream "
     "la nicchia si apra a film troppo popolari.",
     "services/graph/motore.py"),
    ("NICCHIA_PAVIMENTO_VOT_MIN", 40, "DICHIARATO",
     "Pavimento assoluto di voti minimi TMDB per la nicchia: evita film con 3 voti e media 9.0 (Ticket 05).",
     "services/graph/motore.py"),
    ("NICCHIA_DELTA_VAVE_MU", 0.4, "DICHIARATO",
     "Distacco minimo del voto medio del titolo rispetto alla media della sua bolla: VAVE[x] - mu_b >= +0.4 (Ticket 05).",
     "services/graph/motore.py"),
    ("NICCHIA_VAVE_MIN_FILM", 6.8, "DICHIARATO",
     "Pavimento assoluto di voto medio TMDB per film nella nicchia di qualita' (Ticket 05).",
     "services/graph/motore.py"),
    ("NICCHIA_SERIE_OFFSET_VOTO", 0.3, "MISURATO",
     "Offset sistematico dei voti TMDB delle serie rispetto ai film: ~0.3 (Ticket 05 / spec.md §4). "
     "Sottratto da VAVE per le serie in modo coerente su tutti i confronti (pavimento VAVE-0.3 >= 6.8, "
     "delta bolla VAVE-0.3-mu_b >= 0.4 e ranking diff = VAVE-0.3-mu_b), neutralizzando l'inflazione strutturale.",
     "services/graph/motore.py"),
    ("NICCHIA_BONUS_LISTE", 0.15, "DICHIARATO",
     "Bonus moltiplicativo se il titolo compare nelle liste Trakt di altri utenti: (1 + 0.15 * (LISTDEG > 0)) (Ticket 05).",
     "services/graph/motore.py"),
    ("NICCHIA_V_MONDO_FALLBACK", 1000.0, "DICHIARATO",
     "Valore di fallback di V_mondo in caso di bacino debole o assenza di pesi (Ticket 05).",
     "services/graph/motore.py"),
    ("MONDI_DIVERSI_QUANTI", 3, "DICHIARATO",
     "Quanti cataloghi extra, uno per ogni mondo diverso.", "measure/liste.py"),
    ("MONDI_DIVERSI_SOGLIA_FASCIA", 0.5, "INVENTATO",
     "Differenza minima fra due mondi perche' siano «diversi»: |log(voti medi)| > 0,5 (un fattore ~1,65) "
     "oppure medium diverso. La distanza in HOP non serve: sulla mappa la mediana e' 3 e il massimo 5. "
     "Il criterio vero e' fascia x medium, ma la soglia e' inventata. E serve un GUARDIANO DELLA "
     "COERENZA: senza, un mondo «lontano» puo' essere un contenitore eterogeneo (misurato: Star Crystal, "
     "2016: Obama's America, Destructors, Fair Game, New York Doll nello stesso mondo).",
     "measure/liste.py"),
    ("USCITE_NUOVE_DAL", 2025, "DICHIARATO",
     "Da che anno un titolo e' «uscita nuova»: l'anno in corso e quello prima. La lista e' l'unico "
     "lavoro della porta d'ingresso nel meccanismo, quindi questo numero e' visibile.",
     "measure/liste.py"),
    ("USCITE_COLLOCATE_VOTI_MIN", 30, "DICHIARATO",
     "Pavimento di vote_count TMDB per collocare un'uscita recente (Ticket 10). Piu' permissivo del "
     "pavimento del grafo (150) perche' un titolo del 2025-2026 ha per forza pochi voti: alzarlo "
     "svuoterebbe la riga, abbassarlo farebbe entrare roba senza pubblico.",
     "services/graph/uscite.py"),
    ("USCITE_COLLOCATE_VOTO_MIN", 6.2, "DICHIARATO",
     "Pavimento di vote_average TMDB per collocare un'uscita recente (Ticket 10): lo stesso mestiere del "
     "pavimento VAVE (6,4) ma per i recenti, che non hanno ancora una storia.",
     "services/graph/uscite.py"),
    ("USCITE_COLLOCATE_SCHEMA", 1, "TECNICO",
     "Versione del formato di uscite-collocate.npz: una cache con schema diverso si ignora (Ticket 10).",
     "services/graph/uscite.py"),
    ("FILTRO_VS_MODULAZIONE", "modulare", "MISURATO",
     "LA REGOLA DEGLI ASSI: un asse NON deve sostituire l'attivazione (filtrando i titoli dentro i mondi "
     "o riordinando i mondi), deve MODULARLA. Misurato su 60 utenti, 40 titoli per portafoglio: "
     "sostituendo, il riempimento crolla a 3-14 titoli e la copertura del futuro va a 0,0-0,7%; "
     "modulando, il riempimento resta 32 e la copertura 2,3-2,6%, e un terzo dei titoli cambia "
     "(Jaccard 0,67). Vale per tutti gli assi, fascia compresa.",
     "measure/ricetta.py"),
    ("ASSE_PESO", 0.5, "INVENTATO",
     "Quanto un asse extra modula l'attivazione: att x exp(0,5 x (quota_cozy - quota_impegnativo)). "
     "RIMISURATO il 16/10/2026 COL MOTORE VERO (ticket 32): prima questo arbitro usava una formula "
     "lineare e una fascia che RIORDINAVA i mondi — due comportamenti che il prodotto non ha — e le "
     "sue conclusioni descrivevano un motore che non esiste. Adesso: cozy pesato Jaccard 0,61, "
     "impegnativo pesato 0,67: cambiano ENTRAMBI, e la vecchia asimmetria («il cozy cambia un terzo "
     "dei titoli, l'impegnativo NON cambia niente») era un artefatto. E la fascia non fa piu' crollare "
     "la copertura: canone -1 da' Jaccard 0,56 e 2,4% dell'oro (era 0,00 e 0,3%).",
     "measure/ricetta.py"),
    ("DELTA_FASCIA", 1.0, "MISURATO",
     "Di quanto lo slider `canone` sposta la finestra, in spazio LOGARITMICO dei voti: 1,0 = un fattore "
     "e (~2,7x). Calibrato su ricetta.py (60 utenti): modula l'attivazione preservando la copertura "
     "del futuro (nicchia 2,7%, popolare 1,9% vs base 2,6%) con Jaccard 0,56 (nicchia) e 0,37 (popolare) "
     "e liste piene (33 e 26 titoli). Valori inferiori sotto-modulano (0,25 da' Jac ~0,49), superiori "
     "degradano copertura e riempimento.",
     "measure/ricetta.py"),
    # TICKET 19 — I FLAG PER-TITOLO (gemelli dichiarati di `src/catalog/kidsModeFilters.js`).
    ("ADULTO_GENERI", "27,53,80", "DICHIARATO (gemello di kidsModeFilters.js)",
     "I generi che il prodotto chiama «adulto»: Horror, Thriller, Crime. Sono gli stessi che il kids-mode "
     "toglie dalle richieste TMDB; il motore li usa per marcare i titoli PRIMA del taglio, invece di "
     "lasciare che il taglio a valle butti via la pagina. La parita' fra le due liste la prova "
     "scripts/qa/probe-ticket-19-flag.py.", "dataset"),
    ("ADULTO_KEYWORDS", "195669,9194,198385,356759,267122,360629,281741,256466,325693,155477,10292,284439,312898,361470,14964,9826,1849,10714,161919,11192,9964,204950,220192", "DICHIARATO (gemello di kidsModeFilters.js)",
     "Le keyword TMDB che marcano un titolo come adulto/violento (ecchi, hentai, porn, gore, ...). "
     "Identiche a quelle del kids-mode: due liste diverse vorrebbero dire scartare cose diverse da quelle "
     "che il prodotto chiama «adulto».", "dataset"),
    ("ASSE_COZY_GENERI", "35,10751,10749,16", "DICHIARATO (curatela del proprietario)",
     "I generi dell'asse «cozy»: commedia, famiglia, romantico, animazione. Lista PROVVISORIA scritta "
     "dall'autore per provare l'asse: la curatela vera e' del proprietario, e i generi sono la parte "
     "grossolana — le keyword sarebbero piu' fini.",
     "measure/ricetta.py"),
    ("ASSE_IMPEGNATIVO_GENERI", "99,36,10752", "DICHIARATO (curatela del proprietario)",
     "I generi dell'asse «impegnativo»: documentario, storico, guerra. Provvisoria come sopra. NOTA: "
     "il genere «Dramma» (18) e' stato ESCLUSO di proposito — copre meta' del catalogo e non "
     "filtra niente.",
     "measure/ricetta.py"),
    ("SAGHE_ROTTE_SU_SERIE", True, "MISURATO",
     "Le collezioni TMDB esistono solo per i film, quindi la lista «saghe» e' VUOTA per i mondi "
     "televisivi (verificato su due utenti su due). O si costruisce diversamente, o non si propone.",
     "measure/liste.py"),
    ("PENALITA_ASSE_RETRIEVAL", 0.75, "MISURATO",
     "Fattore di penalizzazione per i filtri di retrieval su tono e complessità: exp(-gamma * |slider| * dist). "
     "A slider=0 è una no-op identica a oggi; a slider=+/-1 rimodula del 50-70% la composizione del top-20.",
     "services/graph/assi.py"),
    ("MINIRIGHE_FLOOR_RIGHE", 5, "MISURATO",
     "Sotto questa soglia di righe prodotte scatta il paracadute dei profili corti: anche i semi "
     "`watched` isolati (mai `library`) ricevono una mini-riga 'Perché hai visto X'. Sostituisce la "
     "vecchia passata `RESIDUI_*`, che sullo strato corto dava +0.0029 di `ndcg_2d` solo perche' "
     "`is_tiny_profile` scattava sul sottoinsieme residuo, portava `min_cluster_size` a 1 e creava "
     "righe singleton: un bug travestito da guadagno. Misurato il 10/12/2026 su 100 utenti Trakt "
     "(dev, 99 casi di profilo corto): ndcg_2d 0.1233 -> 0.1307 (+0.0074, IC non calcolato ma "
     "l'effetto e' 2.5x il guadagno del vecchio RESIDUI), rec320 12.27% -> 13.75%, ilsc8 0.085 -> "
     "0.089, badP 1.2% -> 0.7%, righe 4.3 -> 6.1. Costo: coesione 0.316 -> 0.221 e efd_20 0.0294 -> "
     "0.0213 (su un profilo corto la coesione e' rumorosa per costruzione). Sul profilo pieno la "
     "guardia `len(chosen) < 5` non scatta MAI: verificato, riga per riga identica.",
     "banco v2, strato corto, 100 utenti Trakt dev, 10/12/2026 (esperimenti.md E20)",),

    # ---------------------------------------------------------------- banco (misura, non prodotto)
    ("TAGLIO_TEMPORALE", 0.70, "BANCO",
     "Il 70% piu' vecchio della storia semina, il 30% piu' nuovo e' l'oro.", "measure/pesi.py"),
    ("BANCO_MIN_TITOLI", 40, "BANCO",
     "Sotto questo numero di titoli in canone, l'utente non entra nel banco.", "tutti gli arbitri"),
    ("BANCO_UTENTI", int(os.environ.get("UTENTI", 100)), "BANCO",
     "Quanti utenti Trakt. Usati finora: 60 (freddo), 100 (pesi), 120 (alfa, soglia), 253 (equilibrio).",
     "tutti gli arbitri"),
    ("EQUILIBRIO_UTENTI", 300, "ANALISI",
     "Utenti per la misura dell'EQUILIBRIO (la quota di peso delle serie). E' piu' alta degli altri "
     "banchi perche' il sottogruppo «utenti di soli film» e' minoritario: con 100 utenti ne restano 3, "
     "e la mediana non dice piu' niente.",
     "measure/equilibrio.py"),
    ("EQUILIBRIO_MIN_TITOLI", 20, "ANALISI",
     "Titoli minimi per entrare nella misura dell'equilibrio: piu' basso del banco (40) perche' qui "
     "interessa anche chi ha una storia sottile — ed e' proprio il caso sbilanciato.",
     "measure/equilibrio.py"),
    ("FILM_HEAVY_SOTTO", 0.30, "ANALISI",
     "«Utente di soli film» = meno del 30% di serie nella storia. Taglio di analisi, non regola.",
     "measure/equilibrio.py"),
    ("STORIA_CORTA_SOTTO", 60, "ANALISI",
     "«Storia corta» = meno di 60 titoli. Taglio di analisi, non regola.", "measure/equilibrio.py"),

    # ================================================================ I PARAMETRI DI COSTRUZIONE
    # Questi NON governano la camminata: governano gli step che PRODUCONO gli artefatti (`graph/steps/`).
    # Stavano cablati dentro gli script, e due di loro — la tassonomia dei token e i pesi per tipo —
    # erano scritti DUE VOLTE (`steps/05_centroidi_v3.py` e `collocator.py`): cambiarne uno solo li
    # disallineava in silenzio, senza crash e senza numeri che protestassero. E' il ticket 13.
    #
    # ATTENZIONE, e vale per chi legge fra un anno: cambiare uno di questi valori cambia l'impronta
    # della ricetta, quindi invalida l'artefatto del prodotto e il fixture della parita' — ed e' giusto
    # che lo faccia, perche' un grafo ricostruito e' un grafo diverso. Gli script hanno ancora le loro
    # vie di scampo da riga di comando (`RES=100`, `python steps/03... 8 15`): qui ci sono i DEFAULT,
    # cioe' i valori con cui sono stati costruiti gli artefatti che stanno in `graph/data/`.
    ("MOD_EMBEDDING", "qwen3-embedding:0.6b", "TECNICO",
     "Il modello che produce le 35.829 trame (~17 min, 0,6 GB). Non si scarica da solo: "
     "`ollama pull qwen3-embedding:0.6b` prima.", "steps/00_embedding_trame.py"),
    ("TRAMA_TOPK", 30, "SCELTO",
     "I 30 vicini di trama per titolo. Da qui nascono gli 1,65M archi di `eterogeneo-TRAMA`: "
     "alzarlo gonfia un componente che pesa gia' molto.", "steps/01_componente_trama.py"),
    ("TRAMA_SOGLIA", 0.30, "SCELTO",
     "Sotto questa similarita' di trama l'arco non si tiene. Lo script stampa il grado a varie soglie "
     "prima di scegliere, apposta perche' il valore si guarda e non si indovina.",
     "steps/01_componente_trama.py"),
    ("TRAMA_BLOCCO", 2000, "TECNICO",
     "Le righe per blocco nel calcolo della similarita': serve alla memoria, non al risultato.",
     "steps/01_componente_trama.py"),
    ("PARTIZIONE_RES", 200, "SCELTO",
     "La risoluzione di Leiden. 200 e' la prova «bolle piu' piccole»: da qui vengono le 3.497 bolle "
     "finali, dopo la divisione per voti. Si sovrascrive con `RES=100 python steps/02_partizione.py`.",
     "steps/02_partizione.py"),
    ("PARTIZIONE_PESI", [1.0], "SCELTO",
     "I pesi dei componenti nella miscela, uno per argomento da riga di comando. `1.0` = i valori di "
     "base, ed e' quello che ha prodotto gli artefatti attuali.", "steps/02_partizione.py"),
    ("PARTIZIONE_MIN_SIM_KW", 0.12, "SCELTO",
     "Similarita' minima fra due titoli sul solo asse delle keyword, dentro lo shrinkage dei componenti.",
     "steps/02_partizione.py"),
    ("PARTIZIONE_MIN_SIM_CAST", 0.02, "SCELTO",
     "Come sopra, sul cast. E' piu' basso perche' il cast e' molto piu' sparpagliato.",
     "steps/02_partizione.py"),
    ("VOTI_SPREAD_MIN", 10.0, "SCELTO",
     "La divisione per voti: una bolla si spacca solo se lo spread p90/p10 dei SUOI voti supera "
     "questo valore (dopo aver imposto almeno 15 titoli a pezzo). E' la regola che ha prodotto le "
     "3.497 bolle finali: senza, l'eterogeneita' dei voti restava dentro le bolle.",
     "steps/03_divisione_voti.py"),
    ("VOTI_MIN_MEMBRI", 15, "SCELTO",
     "Titoli minimi perche' una bolla possa essere divisa. Sotto, la divisione fa piu' danno che bene.",
     "steps/03_divisione_voti.py"),
    ("VOTI_RISOLUZIONI", (0.05, 0.1, 0.2, 0.4, 0.8), "SCELTO",
     "Le risoluzioni provate IN ORDINE dentro una bolla da spaccare: la prima che regge vince. "
     "Fisse e dichiarate, non una ricerca libera — cosi' il risultato e' riproducibile.",
     "steps/03_divisione_voti.py"),
    ("CENTROIDI_MIN_MEMBRI", 5, "TECNICO",
     "Sotto i 5 titoli una bolla non ha un centroide: e' il motivo per cui l'artefatto del prodotto "
     "ha `termini` per 2.922 bolle su 3.497 e non per tutte.", "steps/04_centroidi.py"),
    ("V3_DF_MIN", 3, "SCELTO",
     "Document frequency minima perche' un token entri nel vocabolario V3: sotto, il token e' troppo "
     "raro per dire qualcosa. E' una delle tre differenze fra lo spazio V1 e il V3.",
     "steps/05_centroidi_v3.py"),
    ("V3_TETTO_IDF", 20.0, "SCELTO",
     "Tetto dell'idf: un token che compare in pochissimi titoli non deve pesare come se fosse "
     "l'unico indizio del catalogo.", "steps/05_centroidi_v3.py"),
    ("PESI_TOKEN", {"ge:": 1.5, "rt:": 1.5, "co:": 0.4, "ca:": 0.4, "di:": 0.8}, "SCELTO",
     "QUESTO VALORE ERA SCRITTO IN DUE POSTI — qui in `steps/05_centroidi_v3.py` e in "
     "`collocator.py` come `PESI_TIPO` — e i due lati del coseno devono parlare la stessa lingua: "
     "cambiarlo in un posto solo non faceva fallire niente, faceva scivolare i punteggi. Genere e "
     "rete contano molto, casa e cast poco, registi in mezzo.",
     "steps/05_centroidi_v3.py + collocator.py"),
    ("COLLOCA_MARGINE", 1.0, "SCELTO",
     "Di quanto un film deve battere la migliore serie per vincere la collocazione: la regola del "
     "medium, misurata nel ticket 03 di `eterogeneo`.", "collocator.py"),
    ("COLLOCA_FATTORE_VOTI", 10.0, "SCELTO",
     "La regola dei voti: si guardano le bolle con mediana dentro [V/10, V*10]. Sceglie il PIANO "
     "prima della stanza — senza, *Il gladiatore II* atterrava in una bolla con mediana 89.",
     "collocator.py"),
    ("MAPPA_INTRA", 6, "SCELTO",
     "I vicini intra-medium di ogni bolla sulla mappa navigabile. Con MAPPA_CROSS fanno i 6+2 archi.",
     "steps/06_mappa.py"),
    ("MAPPA_CROSS", 2, "SCELTO",
     "I ponti verso l'altro medium, scelti per peso. Sono i 2 archi che l'artefatto del prodotto "
     "buttava via prima del 16/10/2026, e senza i quali la diffusione non attraversava mai il confine.",
     "steps/06_mappa.py"),
    # ---------------------------------------------------------------- clustering (Ticket 03 & Ticket 12)
    # Rimossi dal meccanismo di clustering di `interessi.py` (non presenti qui ma prima cablati nel
    # codice): `micro_tau=0.02`, `macro_tau=0.03`, `bisect_cluster`, `calcola_adaptive_floor` e la
    # `unnameable rule` (>12 semi). Sostituiti da Correlation Clustering su `calcola_sim_affinity`.
    ("CLUSTERING_THETA", 0.14, "DICHIARATO",
     "Soglia di affinita' di pareggio nel Correlation Clustering su `calcola_sim_affinity` (Ticket 03, "
     "decisione del proprietario 09/12/2026): separa Harry Potter/LotR da AHX/Leon su S1, eliminando "
     "le catene di micro_tau=0.02 e la doppia metrica di macro_merge/bisect_cluster.",
     "services/graph/interessi.py"),
    ("CLUSTERING_MILP_MAX_COMP", 16, "DICHIARATO",
     "Taglia massima di componente connessa del grafo positivo G+ risolta esattamente via MILP "
     "(scipy.optimize.milp); oltre 16 nodi si usa greedy agglomerativo + local search 1-nodo "
     "(Ticket 03, §A.1).",
     "services/graph/interessi.py"),
    ("CLUSTERING_MIN_PAIR_GUARD", 0.02, "DICHIARATO",
     "Guardia anti-diametro (_enforce_min_pair): se un cluster contiene una coppia interna con "
     "affinita' < 0.02 viene bipartito ricorsivamente rispetto ai due poli (Ticket 03, §A.1-A.2).",
     "services/graph/interessi.py"),
    ("CLUSTERING_COESIONE_COPPIA_MIN", 0.16, "DICHIARATO",
     "Guardia di ammissione per cluster di taglia |C| = 2: coesione media minima >= 0.16 "
     "(decisione del proprietario 09/12/2026, Ticket 03; respinge coppie deboli come 0.143).",
     "services/graph/interessi.py"),
    ("CLUSTERING_COESIONE_MIN", 0.14, "DICHIARATO",
     "Guardia di ammissione per cluster di taglia |C| >= 3: coesione media minima >= 0.14 "
     "(decisione del proprietario 09/12/2026, Ticket 03).",
     "services/graph/interessi.py"),
    ("CLUSTERING_COESIONE_SOLO_LIBRARY", 0.22, "DICHIARATO",
     "Guardia di ammissione per cluster composti al 100% da semi `library` (nessun titolo "
     "visto/amato/piaciuto): richiede coesione media >= 0.22 (Ticket 03, §A.4).",
     "services/graph/interessi.py"),
    ("CLUSTERING_COLL_VINCOLO", True, "DICHIARATO",
     "Vincolo LOCALE sulle collection: se due semi appartengono alla stessa collection (COLL>0) la loro "
     "similarita' viene forzata a 1.0. Serve a impedire che due film della stessa saga finiscano in righe "
     "diverse (caso Avatar 76600/83533, E26/E27). E' un vincolo sull'ARCO, non un moltiplicatore globale: "
     "provato il moltiplicatore x3/x6, unisce gli Avatar ma gonfia il gruppo attorno a loro assorbendo "
     "titoli estranei (Oppenheimer, Avengers, Harry Potter nello stesso cluster da 8).",
     "profilo reale REOZrGNRr3, esperimenti.md E36"),

    ("CLUSTERING_SOCCORSO_CATALOGO", False, "MISURATO",
     "Rete di soccorso per i semi isolati che nemmeno il legame a due passi recupera: si agganciano a un "
     "cluster per affinita' di GENERE (keyword TMDB, la stessa matrice del naming) invece che per "
     "co-visualizzazione. Il grafo dice 'chi li guarda insieme'; il catalogo dice 'che cosa sono', e per un "
     "profilo eclettico e' l'informazione che manca.",
     "profilo reale REOZrGNRr3, esperimenti.md E33/E34. "
     "SPENTO il 12/12/2026: il soccorso aggancia l'orfano a un cluster esistente ma poi la guardia "
     "`_cluster_ammesso` rivaluta il cluster ospite sulla VECCHIA matrice S del grafo, dove S[orfano, "
     "cluster] ~ 0: la coesione crolla, il cluster viene bocciato, e i suoi semi non tornano nel pool "
     "degli orfani. Il rimedio peggiorava cio' che doveva curare. Il soccorso va rifatto come "
     "formazione di NUOVI cluster fra orfani, non come append a cluster esistenti."),

    ("CLUSTERING_SOCCORSO_SOGLIA", 0.20, "INVENTATO",
     "Coseno TF-IDF medio sulle keyword fra il seme orfano e i membri del cluster. Da tarare: 0,20 e' un "
     "punto di partenza scelto perche' due titoli con una keyword forte in comune stanno intorno a 0,2-0,4.",
     "non ancora misurata"),

    ("CLUSTERING_IBRIDO", False, "MISURATO",
     "Rete di soccorso per i semi che il clustering a un passo lascia isolati: si agganciano al cluster "
     "piu' affine solo se la similarita' a DUE passi (diffusione) supera CLUSTERING_IBRIDO_SOGLIA. "
     "Serve perche' col solo passo singolo il profilo reale isolava 27 semi su 41: il 92% delle coppie "
     "non ha arco diretto nella top-100. La diffusione da sola li recupera tutti ma unisce anche "
     "Oppenheimer e Totoro (badP 51,8%, E29).",
     "profilo reale REOZrGNRr3, esperimenti.md E29/E32"),

    ("CLUSTERING_IBRIDO_SOGLIA", 0.50, "INVENTATO",
     "Soglia di similarita' a due passi per agganciare un seme isolato a un cluster. 0,50 = il seme deve "
     "avere in media meta' del vicinato diffuso in comune con i membri del cluster. Da tarare sui dati: "
     "non e' stata ancora esplorata, e finche' non lo e' vale come ipotesi.",
     "non ancora misurata"),

    ("CLUSTERING_ORFANI_FUZZY", False, "MISURATO",
     "Un seme fuori da ogni cluster non contribuisce a niente. Con questo attivo entra nell'avvio PPR dei "
     "primi 2 cluster piu' simili, con peso = peso_segnale * similarita' di CATALOGO * cap. Il catalogo e' "
     "obbligatorio: per un orfano la similarita' di grafo e' ~0 per definizione. I `library` sono esclusi. "
     "brainstorm 12/12/2026. MISURATO E SPENTO: con i tre modi (media, max, profilo di cluster) le righe non "
     "cambiano di una virgola. Le similarita\' di catalogo fra orfano e cluster stanno a 0,005-0,19 (mediana "
     "~0,03): sotto soglia 7 volte su 8, e l\'unico che passa entra con peso 0,014 contro 1 dei membri. Gli "
     "orfani non sono quasi-agganciati: sono lontani anche nel catalogo. Misurato sul profilo reale 70 semi, "
     "12/12/2026.",
     "profilo reale 70 semi, 12/12/2026"),

    ("CLUSTERING_ORFANI_SOGLIA", 0.15, "INVENTATO",
     "Similarita' di catalogo sotto la quale un orfano non vota: sotto, non c'entra.",
     "non misurata"),

    ("CLUSTERING_PROVA_CATALOGO", True, "DICHIARATO",
     "Se due semi non condividono NESSUNA keyword, l'unica prova del legame e' l'arco del grafo: la "
     "similarita' viene allora pesata con min(1, w / CLUSTERING_PROVA_GRAFO_MIN). Non e' un veto: un "
     "legame forte resta intatto, uno debole senza nessuna parola in comune scende sotto theta.",
     "coppie del profilo reale, 12/12/2026"),

    ("CLUSTERING_TEMA_GATE", True, "DICHIARATO",
     "L'INTERRUTTORE DEL SOLO GATE TEMA DEL CLUSTERING (ticket 60). Acceso (default): dentro il "
     "clustering due semi senza keyword nominabile in comune hanno la coppia azzerata — la stessa "
     "regola di `RIGHE_DA_TEMA`, ma questa leva la spegne DA SOLA. Spento: il clustering torna a "
     "vedere il solo grafo (pesi degli archi + moltiplicatore di catalogo) e anche le regole che "
     "agganciano gli isolati (ibrido, lucchetto freddi, soccorso) non chiedono piu' un tema in "
     "comune. La GUARDIA e la NOMINA a valle non si toccano: restano quelle di `RIGHE_DA_TEMA` "
     "(predicato CNF + 4/5 sulla testa). E' la leva della griglia del ticket 60, non un rollback "
     "di prodotto: per quello c'e' `RIGHE_DA_TEMA`.",
     "griglia ticket 60 sul profilo vero, 2026"),

    ("CLUSTERING_TEMA_IDF_MIN", 5.0, "MISURATO",
     "Soglia di RARITA' del tema. Dal ticket 07 NON e' piu' il criterio di ammissione (lo e' la "
     "mappa: una keyword senza etichetta in `ETICHETTE_KW` non forma una riga) — serve solo a "
     "ORDINARE i temi di una riga: fra due keyword portate dallo stesso numero di semi, quella "
     "sopra la soglia e' la piu' specifica e diventa il tema principale. A 5,0 sul canone "
     "16.856 keyword su 16.944 stanno sopra: la soglia separa `anime` (idf 2,97) da `isekai` "
     "(5,95), non il raro dal comune.",
     "banco 40 profili + profilo reale, 14/12/2026"),
    ("RIGHE_DA_TEMA", True, "MISURATO",
     "L'INTERRUTTORE DELLE RIGHE, uno solo (ticket 09). Acceso (default): due semi stanno nella "
     "stessa riga solo se condividono una keyword che ha un'etichetta in mappa (`ETICHETTE_KW`), e "
     "una riga di cluster esce solo se la sua testa conferma il tema. Spento: il veto sulle coppie "
     "e la guardia sulla testa si spengono (le righe tornano a essere quelle del solo grafo + "
     "moltiplicatore) ma il DIRITTO AL NOME resta: la riga si chiama col tema se ce l'ha, "
     "altrimenti «Perché hai visto X». Non ripristina la vecchia classifica a tre fonti: sarebbe "
     "un secondo sistema di naming da tenere allineato. E' la leva di rollback in produzione.",
     "banco 40 profili + profilo reale, 14/12/2026"),

    ("RIGA_TEMA_RAPPORTO", 0.6, "DICHIARATO",
     "Quanto un titolo FUORI tema puo' essere piu' forte di uno che il tema lo porta e restare "
     "davanti. La camminata viene riordinata (ticket 03): un titolo col tema sale, ma solo se il suo "
     "punteggio di PPR e' almeno 0,6 volte quello del titolo senza tema che sta davanti. Sotto 0,6 "
     "il tema perde e la forza resta il criterio: il tema ordina la riga, non la decide.",
     "dichiarato con il ticket 03 di `tema-prima`, 13/12/2026"),

    ("RIGA_TESTA_N", 5, "DICHIARATO",
     "Quanti titoli della testa si guardano per confermare il nome (ticket 05). Prima erano 8 e ne "
     "bastava la meta': con la testa riordinata dal tema, il tema lo si vede nei primi cinque.",
     "ticket 05 di `tema-prima`, 13/12/2026"),

    ("RIGA_TESTA_MIN", 4, "MISURATO",
     "Quanti dei primi `RIGA_TESTA_N` titoli devono portare il tema perche' la riga esca. ERA 3 su 5: "
     "una riga che passa 3/5 ha DUE intrusi su cinque nella prima schermata, e per chi guarda e' un "
     "minestrone (ticket 25). La distribuzione misurata sul banco del giro 5 e' 5/5 37,3% · 4/5 "
     "24,4% · 3/5 29,9% · <=2/5 8,3%: il nuovo cancello (>=4/5) promuove 334 righe su 541 (61,7%). "
     "Il prezzo e' dichiarato: da 545 nomi a ~334, e lo ricostruisce il ticket 26 (generazione per "
     "concetto), non un allentamento.",
     "banco 40 profili (dump-giro5), ticket 25"),
    ("RIGA_TESTA_IGNOTI_MAX", 1, "DICHIARATO",
     "Quanti titoli della testa possono essere IGNOTI (senza keyword ne' fatto strutturale) perche' "
     "il nome sia valutabile (ticket 25). Un titolo senza metadati non e' un no (predicato ternario "
     "del ticket 20) ma non e' nemmeno una prova: con due ignoti su cinque la riga non ha "
     "abbastanza evidenza per dire il proprio nome.",
     "ticket 25 di `tema-prima`, 14/12/2026"),
    ("NAMING_ARRICCHIMENTO_MIN", 3.0, "DICHIARATO",
     "Arricchimento locale minimo perche' un tag possa nominare una riga (ticket 25): la quota del "
     "tag nella TESTA deve essere almeno 3x la prevalenza dello stesso tag nel suo strato "
     "(movie|series x anime|live). E' il test che tiene `magia` su una riga di anime fantasy e "
     "uccide `Anni Quaranta` anche quando il lift dello strato lo lasciasse passare.",
     "ticket 25 di `tema-prima`, 14/12/2026"),
    ("RIGHE_PAVIMENTO", 12, "MISURATO",
     "Il pavimento delle righe SERVITE per chiamata (ticket 08). Sotto questo numero il profilo si "
     "buca: la guardia sulla testa scartava e nessuno riempiva il budget, e 13 profili su 40 "
     "finivano sotto le 12 righe (minimo 4, `09_congruo`). Il ripescaggio riammette le righe "
     "scartate in ordine di conferme decrescenti (prima 2 su 5, poi 1 su 5) FINO AL PAVIMENTO, non "
     "fino a `n`: meglio una riga debole che un buco, peggio un profilo pieno di righe deboli. Per "
     "una chiamata di un solo medium il pavimento e' `min(6, RIGHE_PAVIMENTO)`, perche' l'app "
     "mostra 6+6. DAL TICKET 27 vale SOLO per i profili freddi (`PARACADUTE_SEMI_SOTTO`): sul "
     "profilo caldo i ripescaggi sono spenti, perche' con il cancello a 4/5 (ticket 25) una riga "
     "ripescata e' una riga con nome < 4/5 servita lo stesso.",
     "banco 40 profili, 14/12/2026; spento sui profili caldi dal ticket 27"),
    ("PARACADUTE_SEMI_SOTTO", 10, "DICHIARATO",
     "Sotto quanti semi un profilo e' FREDDO e tiene il RIPESCAGGIO (`RIGHE_PAVIMENTO`): e' l'unico "
     "caso in cui una riga con nome < 4/5 puo' essere servita, perche' un cancello a 4/5 e un "
     "ripescaggio che lo scavalca non stanno insieme (ticket 27, punto 5).",
     "ticket 27 di `tema-prima`, 15/12/2026"),
    ("MINIRIGHE_SPENTE_SOPRA", 20, "DICHIARATO",
     "Sopra quanti semi le mini-righe 'Perche' hai visto X' spariscono del tutto (ticket 27, punto "
     "5). Il ticket dice «profili con >= 40 semi» e questo e' il numero del BANCO (che passa i semi "
     "di tutti e due i medium in una chiamata sola); il serving filtra i semi per medium, e il "
     "profilo vero ne ha 21 (film) e 39 (serie): con la soglia a 40 le mini-righe restavano "
     "accese sul profilo vero. A 20 sono spente su tutti i profili della tornata e restano solo ai "
     "profili davvero corti (< 20 semi per medium). Erano il 24-31% delle righe servite e non sono "
     "mai state giudicate BUONE nella tornata in cieco.",
     "ticket 27 di `tema-prima` + profilo vero, 15/12/2026"),
    ("MINIRIGHE_MARGINE_CAMMINATA", 5, "DICHIARATO",
     "Quante mini-righe candidate in piu' della quota (`MINIRIGHE_MAX`) si paga la camminata PPR. "
     "Pagarla per TUTTI i semi isolati costava 6,5 s per chiamata sui profili random (67 isolati "
     "per 3 mini-righe servite); il margine copre le candidate la cui camminata esce vuota. Era "
     "`_margine_mini = 5` scritto a mano dentro `scaffali` (ticket 12).",
     "misura del ticket 05, 13/12/2026"),
    ("ORFANI_RIGHE_MAX", 3, "MISURATO",
     "Quante righe possono nascere da un SEME ORFANO per profilo (ticket 23). Un seme orfano e' un "
     "seme del profilo che nessuna riga copre: sul profilo vero erano 11 film su 21 e 16 serie su "
     "41. Il seme puo' generare una riga se il suo concetto e' confermato in >= RIGA_TESTA_MIN dei "
     "primi 5 titoli della sua camminata, se non e' un formato e se passa il gate del lift. "
     "Misurato sul profilo vero con lo sweep {2,3,4}: con 2 le righe NOMINATE sono 11, con 3 sono "
     "12 (il gate del ticket 23 chiede >= 12), con 4 non si guadagna niente in piu' — i gruppi "
     "restanti non passano la conferma in testa — e quindi 3 e' il numero piu' piccolo che chiude "
     "il gate. Il tetto esiste perche' l'aumento resti contenuto (gate: <= 760 righe servite sul "
     "banco): con 3 il banco sta sotto il tetto, e spegnendo la regola (`ORFANI_RIGHE_MAX=0`) il "
     "banco scende a 638 righe con la copertura dei semi al 29,0%.",
     "banco 40 profili + profilo vero, giro 5"),
    ("ORFANI_MARGINE", 6, "DICHIARATO",
     "Quanti semi orfani candidati in piu' del tetto (`ORFANI_RIGHE_MAX`) si paga la camminata: la "
     "riga orfana puo' uscire vuota o col concetto non confermato, e il margine copre quei casi "
     "senza pagare una PPR per tutti gli orfani del profilo (67 semi isolati sui profili random). "
     "Con 6 il profilo vero si ferma a 10 righe NOMINATE e il banco a 759 (sotto il tetto di 760); "
     "con 8 il profilo vero arriva a 11 e il banco a 769, SOPRA il tetto: il margine non allunga la "
     "lista in modo arbitrario, allarga la finestra di ricerca — ed e' la ragione per cui e' 6.",
     "banco 40 profili, giro 5"),
    ("ORFANI_SEMI_MAX", 4, "DICHIARATO",
     "Quanti semi orfani entrano al massimo in UNA riga orfana. Due semi che portano lo stesso "
     "concetto fanno una riga (non due) ed e' cosi' che la copertura sale senza righe in piu': "
     "oltre 4 la riga smette di essere «il concetto del seme» e diventa un raggruppamento "
     "arbitrario (il minestrone che il ticket vieta).",
     "profilo vero + banco, giro 5"),
    ("ORFANI_CONCETTI_MAX", 3, "DICHIARATO",
     "Quanti concetti si leggono su ogni seme orfano per cercare un gruppo. Un seme ne porta piu' "
     "di uno (*Avengers: Infinity War* e' «Marvel», «Supereroi», «Spazio»): con uno solo il "
     "raggruppamento non trova mai due semi con lo stesso concetto, che e' il punto del ticket 23.",
     "profilo vero, giro 5"),
    ("CLUSTERING_PROVA_GRAFO_MIN", 1.0, "INVENTATO",
     "Peso di grafo sotto il quale un legame senza keyword condivise viene ridotto in proporzione. "
     "Tarato a occhio sulle coppie note: Avatar 3,77 e Scrubs 3,35 restano intatti; Oppenheimer+Avengers "
     "a 0,45 scende da 0,216 a ~0,10, sotto theta 0,14. Da esplorare sul banco.",
     "non ancora misurata sul banco"),

    ("CLUSTERING_ANCORE_TAU", 0.16, "DICHIARATO",
     "Raggio della 'riga per ancora': un seme forte assorbe i fratelli con similarita' >= tau. Con la "
     "metrica 'ancore' non servono MILP, premerge, staple-diet ne' guardia: chi resta senza fratelli e' "
     "un singleton onesto (loved/liked) o non produce riga (library isolata).",
     "previsione su profilo reale, handoff senior 12/12/2026"),

    ("CLUSTERING_LUCCHETTO_FREDDI", True, "DICHIARATO",
     "Il catalogo aggancia al massimo i semi FREDDI (anno >= 2025) a cluster gia' esistenti, e solo se la "
     "similarita' keyword e' sopra soglia. Non crea mai cluster e non fonde: il one-shot che lo lasciava "
     "agire sui titoli caldi uni' Oppenheimer con Avengers.",
     "one-shot del 12/12/2026"),

    ("CLUSTERING_LUCCHETTO_SOGLIA", 0.20, "INVENTATO",
     "Coseno keyword medio fra seme freddo e membri del cluster ospite. Da tarare.",
     "non misurata"),

    ("CLUSTERING_METRICA", "antihub", "MISURATO",
     "'borsa' = coseno fra le borse dei top-100 vicini (comportamento storico). 'grafo' = pesi veri "
     "degli archi, simmetrizzati con max e riportati su [0,1] col 99o percentile. Serve a provare il "
     "clustering sui legami reali: con 'borsa' due film della stessa saga escono a 0,18 (margine +0,04 "
     "su theta) e il Correlation Clustering li sacrifica; con 'grafo' stanno a 3,77 su 3,77.",
     "misurato sul caso Avatar, esperimenti.md E26/E27. "
     "ACCESA L'11/12/2026 su decisione del proprietario. Scambio misurato su 100 utenti dev (E28): "
     "badP 4,1% -> 0,1% e coesione 0,330 -> 0,426, contro ndcg_2d -0,0036 (-2,2% relativo) e rec320 "
     "-0,25 pp, ridondanza 3,7% -> 6,2%. Il caso che ha motivato la scelta: due film della stessa saga "
     "restavano in due righe perche' sulla borsa la coppia vale 0,1821 (margine +0,042 su theta) e il "
     "Correlation Clustering la scambiava via; sui pesi veri vale 3,77 su 3,77."),

    ("CLUSTERING_ORFANI_SECONDO_PASSO", True, "DICHIARATO",
     "I semi rimasti orfani vengono ri-clusterizzati FRA LORO su similarita' di catalogo, con soglia molto "
     "piu' bassa, ed entrano come righe NUOVE esenti dalla guardia di coesione (che si misura sul grafo, "
     "dove valgono zero). Non tocca i cluster del grafo.",
     "profilo reale 70 semi, 12/12/2026: 6 gruppi formati (es. Chien 51 + Cyrano, 'Intelligenza artificiale')"),

    ("CLUSTERING_ORFANI_SECONDO_THETA", 0.06, "MISURATO",
     "Soglia di correlazione sul catalogo per il secondo passaggio. I coseni keyword fra orfani hanno "
     "mediana 0,03: 0,06 raccoglie le coppie con un tema visibile. Sweep 0,06/0,04/0,03 dava risultati "
     "identici, quindi il limite non e' la soglia ma la selezione.",
     "profilo reale, sweep 12/12/2026"),

    ("CLUSTERING_ORFANI_SECONDO_GUARDIA", 0.05, "INVENTATO",
     "Guardia minima di coppia per il secondo passaggio: piu' bassa della principale perche' qui si "
     "raccolgono gli avanzi e una riga debole e' meglio di un seme perso.",
     "non misurata"),

    ("FUSIONE_IMPRONTA", True, "MISURATO",
     "Fusione di CONTENUTO fra due righe quando le loro impronte sul grafo (top-100 proiettata sui semi, "
     "pesata per tipo di segnale) superano la soglia. Non e' la RBO sulle uscite: Dark fantasy vs Mushishi "
     "ha RBO 0,20 ma impronta 0,66, perche' i cap anti-saga rendono diversi i top-20 di righe che insistono "
     "sulla stessa zona. La riga fusa viene RIGENERATA dai semi uniti, non concatenata.",
     "profilo reale 70 semi, 12/12/2026"),

    ("FUSIONE_IMPRONTA_SOGLIA", 0.20, "MISURATO",
     "Soglia di impronta. A 0,20 si fondono Dark fantasy+Mushishi (0,66) e Magia+Isekai (0,24), e resta "
     "FUORI Medical drama+Sitcom (0,16), l'unica fusione sbagliata osservata. A 0,25 gli isekai restano "
     "separati; a 0,15 entra anche Medical+Sitcom.",
     "sweep sul profilo reale 12/12/2026"),

    ("FUSIONE_IMPRONTA_MAX_SEMI", 8, "INVENTATO",
     "Tetto di semi della riga risultante: una fusione non puo' creare un blocco ingestibile. Con 8 la "
     "fusione degli isekai sta esattamente al limite, quindi nuovi semi isekai non verrebbero assorbiti.",
     "non misurato"),

    ("ORDINA_ETA_TAU_GIORNI", 45.0, "INVENTATO",
     "Costante di decadimento della recenza: exp(-eta_mediana/tau). Si usa la MEDIANA delle eta' dei semi, "
     "non la minima: una riga con un solo seme fresco su quattro non e' 'recente'. I semi senza data "
     "(watchlist) non entrano nella mediana.",
     "profilo reale, 12/12/2026"),

    ("ORDINA_BOOST_RECENZA", 0.8, "MISURATO",
     "Fattore della recenza MOLTIPLICATIVA: U = (0,40 segnale + 0,30 coesione + 0,10 nominata) * (1 + k*recency). "
     "Additiva non spostava nulla (una posizione). Misurato sul profilo reale: a k=0,8 Sitcom (semi a 1 e 14 "
     "giorni) passa dal 4o al 1o posto, a k=4 sale anche Isekai; Dark fantasy (260-277 giorni) resta servita "
     "in tutti i casi. Il taglio a MAX_SCAFFALI_SERVITI usa u_base SENZA boost, quindi la recenza non puo' "
     "eliminare righe storiche.",
     "profilo reale, 12/12/2026"),

    ("CLUSTERING_STAPLE_MAX_SEMI", 25, "DICHIARATO",
     "Valvola staple-diet split (abbassata da > 40 a > 25 semi): oltre questa soglia il cluster "
     "viene ri-partizionato tramite Correlation Clustering con theta alzato (Ticket 03, §A.5).",
     "services/graph/interessi.py"),
    ("CLUSTERING_STAPLE_DELTA_THETA", 0.05, "DICHIARATO",
     "Incremento ricorsivo di theta applicato nello staple-diet split (> 25 semi) al posto di "
     "bisect_cluster (Ticket 03, §A.5).",
     "services/graph/interessi.py"),
    ("CLUSTERING_PREMERGE_SAGHE", True, "DICHIARATO (eccezione unica a §A.4)",
     "Pre-merge sulle saghe (Ticket 12 / E08): dopo il Correlation Clustering unisce in un solo "
     "passaggio (union-find) i cluster che condividono semi con la stessa `COLL > 0`, senza chiedere "
     "permesso alla coesione (una saga e' un interesse per definizione: unica eccezione dichiarata a §A.4). "
     "Si applica solo ai film perche' `COLL` esiste solo sui film (11,9% del canone; sulle serie non "
     "esiste un campo equivalente e non si usano euristiche sul titolo). Se l'unione supera "
     "CLUSTERING_STAPLE_MAX_SEMI scatta comunque lo split a theta alzato.",
     "services/graph/interessi.py"),

    # ------------------------------------------------- fase 2: similarita' e partizionatore alternativi
    # Tutto SPENTO per default: main resta con 'grafo' + Correlation Clustering + guardia di
    # coesione. Le configurazioni A/B si accendono scrivendo l'attributo (o CLUSTERING_METRICA).
    ("CLUSTERING_PPR_PASSI", 2, "SCELTO",
     "Passi di propagazione della similarita' PPR-rarita (approccio A): 2 passi, come la diffusione, "
     "perche' ogni passo in piu' moltiplica il numero di non-zeri per ~100 (nnz^passi) e il budget di "
     "latenza e' 1,5 s per l'intera generazione.",
     "services/graph/interessi.py, .scratch/diagnosi-orfani/misura_config.py"),
    ("CLUSTERING_PPR_DAMPING", 0.85, "SCELTO",
     "Damping del restart nella propagazione PPR-rarita: 0,85 e' il valore classico di PageRank (la "
     "massa decade di 1/7 per passo) e tiene la similarita' locale invece di colorare tutto il grafo.",
     "services/graph/interessi.py"),
    ("CLUSTERING_PPR_TOP", 200, "SCELTO",
     "Quanti nodi di massa MAGGIORE per seme restano nell'impronta PPR-rarita: senza il taglio il "
     "coseno e' fra vettori sparsi su ~10^4 nodi (la coda di due passi) e vale 0,02-0,05 per tutti. "
     "E' la stessa idea della borsa dei 100 vicini, applicata alla massa invece che al grado.",
     "services/graph/interessi.py, .scratch/diagnosi-orfani/misura_config.py"),
    ("CLUSTERING_ANTIHUB_TOP_K", 20, "SCELTO",
     "Top-k vicini per nodo su cui si cercano i PONTI dell'approccio B: il ponte e' la ragione per cui "
     "esiste la metrica, e 20 e' il ventaglio minimo che contiene un intermediario di nicchia.",
     "services/graph/interessi.py"),
    ("CLUSTERING_ANTIHUB_BRIDGE", 0.7, "SCELTO",
     "Peso del ponte a un intermediario non-hub (Adamic-Adar) nell'approccio B: un legame a un passo "
     "vale il 70% di un legame diretto, e la penalizzazione sul grado toglie il ponte agli hub.",
     "services/graph/interessi.py"),
    ("CLUSTERING_PARTIZIONATORE", "correlation", "SCELTO",
     "'correlation' = Correlation Clustering storico (MILP <= 16, greedy+LS sopra); 'leiden-cpm' = "
     "comunita' di Leiden con partizione CPM. Leiden assegna OGNI nodo a una comunita' (le comunita' "
     "di UN seme vanno negli isolati: non sono cluster), quindi i semi isolati spariscono per "
     "costruzione; CPM e non RB perche' in RB il termine di risoluzione dipende dalla densita' del "
     "grafo e due profili diversi non sarebbero confrontabili. "
     "MISURATO E BOCCIATO DAL TICKET 60 (giro 22): su `payload_tutti60.json` leiden-cpm copre piu' "
     "semi di correlation (43/60 contro 42/60, 0 nomi non confermati), ma sul banco 40 «sporca» le "
     "liste servite (45 FALSE su 19.623 titoli contro 0) e porta `tema_in_3dei5` da 86,5% a 86,4% "
     "sotto il gate; la latenza media per chiamata va da 999 ms a 1283 ms. Resta la leva di "
     "esperimento (env/attributo), NON il default. "
     "MISURATO E BOCCIATO ANCHE COL TICKET 61 (giro 23): con i due vincoli — taglia minima 3 semi "
     "(riaggancio o isolati) e numero di righe-candidate prefissato K (per fusione o per bisezione), "
     "a qualunque gamma — leiden-cpm non arriva al baseline: la taglia minima 3 perde l'Epica e "
     "Witch Hat (massimo 39/60), K o e' inerte (K >= 10) o perde l'Epica (K 3-9), e le uniche "
     "configurazioni sopra 42/60 (43 e 44) portano la riga `Harem` che il ticket non vuole. "
     "Fase 2 non eseguita: default invariato a `correlation`.",
     "profilo vero + banco 40, giri 22-23"),
    ("CLUSTERING_LEIDEN_GAMMA", 0.14, "SCELTO",
     "Risoluzione di CPM = la stessa soglia di pareggio del Correlation Clustering (0,14): con CPM "
     "l'arco di peso w entra nella funzione obiettivo come w - gamma, quindi gamma = theta significa "
     "'un legame piu' forte di theta giustifica stare insieme'. Cosi' i due partizionatori chiedono "
     "la STESSA cosa e sono confrontabili; con gamma <= 0 si torna alla ricerca per bisezione del "
     "numero target di comunita'.",
     "services/graph/interessi.py, .scratch/diagnosi-orfani/misura_config.py"),
    ("CLUSTERING_LEIDEN_SEED", 42, "DICHIARATO",
     "Seme di Leiden: due esecuzioni sulla stessa matrice danno la stessa partizione (nessun "
     "campionamento casuale lasciato al caso: il seme e' fisso e verificato da un test).",
     "services/graph/interessi.py"),
    ("CLUSTERING_LEIDEN_PER_CLUSTER", 6, "SCELTO",
     "Semi medi per comunita' usato per calcolare il numero target di comunita' di Leiden (in Home si "
     "servono al massimo ~14 righe): e' 'quanti semi stanno in una riga', non 'quante righe voglio'.",
     "services/graph/interessi.py"),
    ("CLUSTERING_LEIDEN_K", 0, "SCELTO",
     "TICKET 61 (G23) — NUMERO DI RIGHE-CANDIDATE PREFISSATO per medium (film e serie separate, "
     "come fa gia' la pipeline). 0 = spento, cioe' il comportamento storico. Il vincolo conta le "
     "comunita' da ALMENO DUE SEMI (le uniche che possono diventare riga); i semi isolati restano "
     "nel loro canale. Ha effetto solo con `CLUSTERING_PARTIZIONATORE=leiden-cpm`. MISURATO E "
     "BOCCIATO SUL PROFILO VERO (giro 23): con K in 3-9 si perde l'Epica o si scende a 27-40/60, con "
     "K >= 10 il vincolo e' inerte (43/60 come senza K); nessun valore batte il baseline 42/60 "
     "senza la riga `Harem`. Resta spento di default.",
     "profilo vero, griglia giro 23"),
    ("CLUSTERING_LEIDEN_K_MODO", "merge", "SCELTO",
     "TICKET 61 (G23) — COME si arriva a K. 'merge': si parte dalla partizione alla gamma attiva e "
     "si FONDONO le comunita' piu' piccole in quella con cui hanno il peso totale maggiore finche' "
     "ne restano K (`interessi._fondi_fino_a_k`). 'bisection': si cerca per bisezione la gamma che "
     "produce K comunita' di Leiden — la leva che il giro 22 aveva gia' bocciato (sul profilo vero "
     "non raggiunge K sotto il numero di componenti connesse del grafo, e ad alta risoluzione perde "
     "l'Epica). MISURATO (giro 23): 'merge' e' la meno peggio, 'bisection' con K = 3-4 mette tutto "
     "negli isolati (0 righe servite) e con K = 10-13 scende a 37/60 con un nome non confermato. "
     "Ha effetto solo con `CLUSTERING_LEIDEN_K` > 0.",
     "profilo vero, griglia giro 23"),
    ("CLUSTERING_LEIDEN_MIN_SIZE", 1, "SCELTO",
     "TICKET 61 (G23) — TAGLIA MINIMA DI UNA COMUNITA' DI LEIDEN: nessuna comunita' con meno di "
     "questi semi diventa riga. 1 = spento, cioe' il comportamento storico (anche le comunita' di "
     "un seme escono dalla partizione; la pipeline le manda negli isolati). Con m > 1 i membri "
     "delle comunita' troppo piccole non spariscono mai: o si fondono in una comunita' abbastanza "
     "grande (`CLUSTERING_LEIDEN_MIN_MODE='riaggancio'`) o tornano SEMI ISOLATI "
     "(`'isolati'`), dove agiscono le regole di aggancio e il paracadute delle mini-righe. "
     "MISURATO E BOCCIATO SUL PROFILO VERO (giro 23): con m = 3 si scende a 39/60 (`isolati`) e "
     "38/60 (`riaggancio`) a qualunque gamma fra 0,04 e 0,30, perdendo l'Epica 4 e Witch Hat. "
     "Vedi `interessi._rispetta_min_size`.",
     "profilo vero, griglia giro 23"),
    ("CLUSTERING_LEIDEN_MIN_MODE", "isolati", "SCELTO",
     "TICKET 61 (G23) — DOVE FINISCONO I MEMBRI DI UNA COMUNITA' SOTTO `CLUSTERING_LEIDEN_MIN_SIZE`: "
     "'isolati' = una lista per seme, cosi' la pipeline li mette in `isolated` (regole di "
     "aggancio esistenti); 'riaggancio' = la comunita' piccola si FONDE con la comunita' "
     "abbastanza grande con cui ha il peso totale maggiore (`sum A[i,j]`), e solo se non ce n'e' "
     "nessuna resta isolata. MISURATO (giro 23): con m = 3 `isolati` 39/60 contro `riaggancio` "
     "38/60; con m = 2 `riaggancio` arriva a 44/60 ma con la riga `Harem` e il film ribattezzato "
     "«Animazione d'autore». Ha effetto solo con `CLUSTERING_LEIDEN_MIN_SIZE` > 1.",
     "profilo vero, griglia giro 23"),
    ("CLUSTERING_AMMISSIONE_POTA", False, "SCELTO",
     "SPENTO di default. Se acceso, `ammetti_e_pota_cluster` sostituisce `_cluster_ammesso`: scarta le "
     "comunita' con un nodo a grado interno 0 e quelle con conduttanza sopra soglia, e i membri "
     "scartati TORNANO nel pool degli isolati (il bug spento in produzione il 12/12 li faceva sparire).",
     "services/graph/interessi.py"),
    ("CLUSTERING_POTA_CONDUCTANCE", 0.90, "SCELTO",
     "Soglia di conduttanza oltre la quale una comunita' viene scartata: conduttanza ~0 = gruppo chiuso "
     "su di se', ~1 = tutto verso fuori. 0,90 lascia passare solo i gruppi che hanno quasi tutto il "
     "loro volume all'interno.",
     "services/graph/interessi.py"),

    # ---------------------------------------------------------------- accorpamento RBO (Ticket 08)
    ("ACCORPA_RBO_P", 0.85, "DICHIARATO",
     "Persistenza p di Rank-Biased Overlap (RBO) troncato sui primi 20 titoli gia' diversificati "
     "(Ticket 08 / §B.6, §C.10): pesa la testa della lista (~3x sui primi 5 posti rispetto a 15-20) "
     "al posto del Jaccard piatto sui top-10 grezzi.",
     "services/graph/interessi.py"),
    ("ACCORPA_RBO_HARD", 0.45, "DICHIARATO",
     "Soglia rigida di overlap RBO oltre la quale due righe candidate non possono essere servite "
     "entrambe nella selezione (Ticket 05 / Ticket 08, §B.6): sostituisce Jaccard >= 0.50 sui top-10 grezzi.",
     "services/graph/interessi.py"),
    ("ACCORPA_RBO_FUSIONE", 0.40, "DICHIARATO",
     "Soglia RBO sotto ACCORPA_RBO_HARD per l'accorpamento di sola attribuzione (peso 0 nel restart "
     "della riga ospite, un solo round senza transitivita', §C.11-C.12, Ticket 08): i semi della riga "
     "minore si segnano coperti sulla riga ospite senza cambiarne i titoli.",
     "services/graph/interessi.py"),

    # ---------------------------------------------------------------- selezione e ordine (Ticket 05)
    ("SELEZIONE_LAMBDA_Q", 0.35, "DICHIARATO",
     "Peso lambda_q della qualita' intrinseca q_r nella funzione obiettivo del selettore submodulare "
     "greedy (Ticket 05 / §B.6).",
     "services/graph/interessi.py"),
    ("SELEZIONE_LAMBDA_OV", 0.60, "DICHIARATO",
     "Penalita' lambda_ov di overlap RBO fra coppie di righe selezionate nel selettore submodulare "
     "greedy (Ticket 05 / §B.6).",
     "services/graph/interessi.py"),
    ("SELEZIONE_Q_ALPHA", 0.70, "DICHIARATO",
     "Esponente alpha della coesione nella qualita' intrinseca della riga "
     "q_r = coesione(r)^alpha * (1 + beta * 1[ha almeno un seme loved/liked]) (Ticket 05 / §B.6).",
     "services/graph/interessi.py"),
    ("SELEZIONE_Q_BETA", 0.25, "DICHIARATO",
     "Bonus moltiplicativo beta nella qualita' intrinseca q_r quando la riga contiene almeno un seme "
     "loved o liked (Ticket 05 / §B.6).",
     "services/graph/interessi.py"),
    ("SELEZIONE_TAU_STOP", 0.04, "DICHIARATO",
     "Soglia minima di guadagno marginale per il budget dinamico (Ticket 05 / §B.6-B.7): dalla seconda "
     "riga in poi, una candidata si aggiunge solo se Delta_U >= SELEZIONE_TAU_STOP.",
     "services/graph/interessi.py"),
    ("SOPRAINSIEME_RBO_ECCEZIONE", True, "DICHIARATO",
     "TICKET 59 (G21) — REGOLA DEL SOPRAINSIEME nel selettore greedy. Quando il candidato A ha come "
     "semi un SOPRAINSIEME PROPRIO dei semi di un candidato B gia' scelto (B ⊂ A), la collisione "
     "RBO fra i due non e' un divieto: A resta in gara, e se entra B esce (sostituzione: A ne "
     "copre tutti i semi e ne aggiunge). Il guadagno di A e' gia' netto (`new_cov` conta solo i "
     "semi non ancora coperti) e la penale di sovrapposizione resta piena; sotto "
     "`SELEZIONE_TAU_STOP` la scelta si riapre fino a `SOPRAINSIEME_TAU_STOP`. La collisione RBO "
     "fra candidati sovrapposti SENZA contenimento resta un divieto, e un sottoinsieme di una "
     "riga gia' scelta resta vietato. Con `False` si torna al comportamento del giro 20.",
     "services/graph/interessi.py"),
    ("SOPRAINSIEME_TAU_STOP", 0.02, "DICHIARATO",
     "TICKET 59 (G21) — soglia di RIAPERTURA della regola del soprainsieme: una candidata che e' "
     "soprainsieme proprio di una riga gia' scelta entra anche sotto `SELEZIONE_TAU_STOP` (0,04) "
     "se il suo guadagno netto arriva a 0,02. Misurato sul payload60: `Epica storica e medievale` "
     "(4 semi) ha guadagno netto 0,0316 contro il sottoinsieme da 2 semi gia' scelto — sopra 0,02, "
     "sotto 0,04.",
     "services/graph/interessi.py"),
    ("MMR_GAMMA", 0.30, "DICHIARATO",
     "Peso della penalita' di ridondanza RBO rispetto agli ultimi 2 slot piazzati nell'ordinamento "
     "Utility-MMR degli scaffali (Ticket 05 / §B.8).",
     "services/graph/interessi.py"),
    # ---------------------------------------------------------------- giro 7 (ticket 28-30)
    ("CONCETTI_ATTIVI_FINESTRA12", True, "DICHIARATO",
     "Il filtro hard della finestra 12 (ticket 29, M1): nei primi `FINESTRA_12_SLOT` titoli di "
     "ogni riga servita i titoli che NON portano il nome (FALSE espliciti) si tolgono, non si "
     "riordinano; un titolo senza metadati resta (UNKNOWN) e si conta.",
     "ticket 29 di `tema-prima`, giro 7"),
    ("FINESTRA_12_SLOT", 20, "DICHIARATO",
     "Fin dove arriva il filtro hard (ticket 29, M1): i primi 20 titoli. Oltre, la coda non si "
     "paga ne' si mostra nei primi 12.",
     "ticket 29 di `tema-prima`, giro 7"),
    ("FINESTRA_12_MIN_TRUE", 8, "DICHIARATO",
     "Quanti TRUE servono nei primi 12 perche' la riga esca (ticket 29, M1). Il ticket chiede "
     "10/12 con <= 2 UNKNOWN; con 10/12 il pool mediano per medium CROLLAVA a 7 righe (da 10) e "
     "quello per profilo da 19 a 14 — la clausola di falsificazione della consulenza dice «se il "
     "pool mediano per medium scende sotto 7, la soglia di lunghezza minima va tarata a 8-10 "
     "titoli: meglio una riga da 8 titoli veri che una da 12 con 4 intrusi». Tarato a 8: 0 FALSE "
     "espliciti nei primi 12 resta il vincolo rigido, e Purity@12 resta 100%.",
     "ticket 29 di `tema-prima`, giro 7"),
    ("FINESTRA_12_MAX_IGNOTI", 4, "DICHIARATO",
     "Quanti titoli senza metadati (UNKNOWN) sono ammessi nei primi 12 (ticket 29, M1): 4 accanto "
     "a 8 TRUE (era 2 accanto a 10) — la riga resta pura, il denominatore di Purity@12 li esclude.",
     "ticket 29 di `tema-prima`, giro 7"),
    ("FINESTRA_12_PAVIMENTO", 0.01, "DICHIARATO",
     "Pavimento di punteggio del filtro hard, in quota del top-1 (ticket 29, M1): sotto l'1% del "
     "punteggio migliore il titolo e' coda, non raccomandazione.",
     "ticket 29 di `tema-prima`, giro 7"),
    ("FINESTRA_12_CODA_CAP", 60, "DICHIARATO",
     "Tetto della lista servita dopo la testa `L*` (ticket 47, G13-1): la coda per lo scroll "
     "Stremio entra SOLO se il titolo e' TRUE sul nome (0 FALSE in tutta `sh.titoli`), fino a "
     "questo tetto. Era il vecchio tetto fisso della coda in `seleziona_lunghezza_ottima` (60).",
     "ticket 47 di `tema-prima`, giro 13"),
    ("RIGA_LEN_MIN", 8, "DICHIARATO",
     "Lunghezza minima di una riga dopo il filtro hard (ticket 29, M1): sotto, la riga MUORE "
     "invece di riempirsi con la coda sporca. Otto titoli veri valgono piu' di dodici con quattro "
     "intrusi.",
     "ticket 29 di `tema-prima`, giro 7"),
    ("POOL_MAX_CONDIVISI_12", 2, "DICHIARATO",
     "Quanti titoli possono essere condivisi nei primi 12 fra due righe del pool (ticket 29, M4): "
     "al massimo 2 (16,7% dei 12 che i valutatori vedono).",
     "ticket 29 di `tema-prima`, giro 7"),
    ("BOARD_MAX_CONDIVISI_12", 1, "DICHIARATO",
     "Quanti titoli condivisi nei primi 12 fra due righe della STESSA giornata (ticket 29, M4): "
     "al massimo 1, oltre ai 0 condivisi nei primi 5.",
     "ticket 29 di `tema-prima`, giro 7"),
    ("BROAD_NON_NUDO", True, "DICHIARATO",
     "Un concetto `broad` (prevalenza > 7% nello strato, o coerenza interna sotto il 30° "
     "percentile, o ruolo demografico) non puo' uscire nudo come nome di riga (ticket 29, M5): "
     "o si compone con un concetto specifico, o si specializza con un qualificatore, o si scarta.",
     "ticket 29 di `tema-prima`, giro 7"),
    ("CONFLITTO_MIN_SET", 10, "DICHIARATO",
     "Sotto quanti titoli un concetto e' troppo piccolo perche' il containment con un altro "
     "concetto significhi qualcosa (ticket 29, M4): un sottoinsieme di 3 titoli sta dentro "
     "qualunque cosa e non e' un conflitto.",
     "ticket 29 di `tema-prima`, giro 7"),
    ("CONFLITTO_FRA_CONCETTI", True, "DICHIARATO",
     "Il filtro di conflitto fra concetti (ticket 29, M4) sui blueprint: due concetti in conflitto "
     "nello stesso strato non pagano due colonne PPR — entra il primo dell'ordine, il secondo si "
     "scarta. Spento: si torna a pagare tutte le colonne (leve per misurare).",
     "ticket 29 di `tema-prima`, giro 7"),
    ("TITLECOER_ATTIVO", False, "MISURATO",
     "TitleCoer spento (ticket 28): l'hold-out da 200 coppie etichettate a mano dice che il test "
     "non separa (AUC 0.615; il punto operativo che tiene le vere perse sotto il 10% rimuove il "
     "6% delle incidentali contro il 70% chiesto). L'artefatto resta prodotto con i numeri.",
     ".scratch/tema-prima/holdout-g7.json, giro 7"),

    # ---------------------------------------------------------------- giro 8 (ticket 31-36)
    ("BROAD_SPEC_SOGLIA", 0.45, "DICHIARATO",
     "Un concetto e' LARGO (e quindi non puo' essere il nome da solo, ticket 32) quando "
     "`broad-specific.json` lo dichiara `broad` E il suo punteggio continuo di specificita' "
     "`spec` sta sotto questa soglia. La soglia e' quella che l'artefatto stesso dichiara in "
     "`manifest.soglie.broad_spec_thresh` (= 0.45, la definizione di `spec_bassa`). Misurato sul "
     "banco del giro 7: la sola bandierina `broad` bocciava 193 righe (comprese «Isekai», "
     "«Nordic noir», «Mecha»), `spec < 0.60` ne bocciava 72 (e su un profilo su due tagliava il "
     "57% delle righe, comprese «Dark fantasy» e le faccette «Natale · anni 2000»), `spec < 0.45` "
     "ne boccia 25: Romantico 9, Anime 6, Vita quotidiana 2, Shonen 2, Liceo giapponese 2, "
     "Concerti 2, Shōjo 1, Ecchi 1.",
     "ticket 32 di `tema-prima`, giro 8"),
    ("SPEC_MIN_SEMI", 2, "DICHIARATO",
     "Quanti SEMI della riga deve coprire la voce specializzata perche' la specializzazione "
     "costruttiva `Broad x Genere/Tono` (ticket 32) entri: il tema del cluster la dichiara, non "
     "solo la testa.",
     "ticket 32 di `tema-prima`, giro 8"),
    ("L_OTT_MIN", 8, "DICHIARATO",
     "Lunghezza minima della testa di una riga nella scelta del prefisso ottimo L* (ticket 34): "
     "sotto questa soglia la riga muore, come con `RIGA_LEN_MIN`.",
     "ticket 34 di `tema-prima`, giro 8"),
    ("L_OTT_MAX", 20, "DICHIARATO",
     "Lunghezza massima del prefisso ottimo L* (ticket 34): la coda oltre L* non e' testa.",
     "ticket 34 di `tema-prima`, giro 8"),
    ("L_OTT_HEAD_EVAL", 12, "DICHIARATO",
     "I primi quanti titoli di L* devono stare sotto la purezza proporzionale (ticket 34): "
     "`n_true(min(L*,12)) / min(L*,12) >= 0.75` e 0 FALSE.",
     "ticket 34 di `tema-prima`, giro 8"),
    ("L_OTT_MIN_TRUE_RATIO", 0.75, "DICHIARATO",
     "Purezza proporzionale richiesta sui primi min(L*,12) titoli della riga (ticket 34): 9 veri "
     "su 12 bastano, 8 no. Sostituisce la soglia rigida 8/12 della finestra 12.",
     "ticket 34 di `tema-prima`, giro 8"),
    ("L_OTT_MAX_UNKNOWN_RATIO", 0.25, "DICHIARATO",
     "Quota massima di titoli IGNOTI (senza metadati) nei primi min(L*,12) titoli (ticket 34).",
     "ticket 34 di `tema-prima`, giro 8"),
    ("L_OTT_UNKNOWN_CREDIT", 0.25, "DICHIARATO",
     "Quanto pesa un titolo IGNOTO nella purezza efficace `P_eff` di L* (ticket 34): 0.25. Un "
     "titolo senza metadati non e' una negazione, ma non e' nemmeno una conferma.",
     "ticket 34 di `tema-prima`, giro 8"),
    ("L_OTT_ETA", 2.0, "DICHIARATO",
     "Esponente della purezza nell'obiettivo `J(L) = P_eff(L)^2 * Rel_DCG(L)^0.5 * (1-e^{-L/6})` "
     "(ticket 34): la purezza conta piu' della copertura.",
     "ticket 34 di `tema-prima`, giro 8"),
    ("L_OTT_RHO", 0.5, "DICHIARATO",
     "Esponente della rilevanza DCG nell'obiettivo J(L) (ticket 34).",
     "ticket 34 di `tema-prima`, giro 8"),
    ("L_OTT_TAU_LEN", 6.0, "DICHIARATO",
     "Costante di saturazione della copertura `1 - e^{-L/tau}` nell'obiettivo J(L) (ticket 34).",
     "ticket 34 di `tema-prima`, giro 8"),
    ("POOL_MAX_COEF12", 0.20, "DICHIARATO",
     "Overlap Coefficient sui primi 12 (`|A n B| / min(|A|,|B|)`) oltre il quale due righe del "
     "pool collidono (ticket 35): protegge le righe da 8-10 titoli, che l'overlap assoluto non "
     "vedrebbe.",
     "ticket 35 di `tema-prima`, giro 8"),
    ("PEELING_MIN_RETENTION", 0.65, "DICHIARATO",
     "Exclusive Peeling (ticket 35): quando due righe collidono si sottraggono i top-12 gia' presi "
     "e la seconda resta solo se conserva almeno questa quota della rilevanza media originale, "
     "L* >= 8 e purezza intatta.",
     "ticket 35 di `tema-prima`, giro 8"),
    ("RIGA_SEMI_MIN", 2, "DICHIARATO",
     "Semi minimi di una riga servita (ticket 35): una riga da 1 seme e' un «interesse mai "
     "espresso». Eccezione dichiarata: 1 seme `loved` con lift >= 8 e width_index < 0.35.",
     "ticket 35 di `tema-prima`, giro 8"),
    ("Q_UTILITA_ATTIVA", True, "DICHIARATO",
     "L'utilita' del pool e' `Q(r)` (ticket 32, §2.2) e non la sola confidenza: premia la "
     "specificita' del nome, la lunghezza L* e i semi loved/liked. Spento: torna `confidenza`.",
     "ticket 32 di `tema-prima`, giro 8"),
    ("Q_REGIME_K_MIN", 7, "DICHIARATO",
     "Fino a quante righe per medium il gate a due regimi (ticket 32/35) ammette Q >= 0.55 "
     "(regime basso). Sopra, serve Q >= 0.72.",
     "ticket 32 di `tema-prima`, giro 8"),
    ("Q_REGIME_K_MAX", 10, "DICHIARATO",
     "Tetto di righe per medium del gate a due regimi (ticket 35): oltre non si aggiunge altro.",
     "ticket 32 di `tema-prima`, giro 8"),
    ("Q_SOGLIA_BASSA", 0.55, "DICHIARATO",
     "Soglia di Q nel regime basso (fino a `Q_REGIME_K_MIN` righe per medium), ticket 32.",
     "ticket 32 di `tema-prima`, giro 8"),
    ("Q_SOGLIA_ALTA", 0.64, "DICHIARATO",
     "Soglia di Q nel regime alto (oltre `Q_REGIME_K_MIN` righe per medium): il pool cresce solo "
     "con righe da BUONA, ticket 32. TICKET 44 (G11-3): da 0,72 a 0,64 per i soli concetti "
     "SPECIFICI / con clausola CNF verificata — il `broad` resta a `Q_SOGLIA_ALTA_BROAD` (0,72) e "
     "resta comunque vietato nudo (ticket 32). Recupera 15-20 righe pulite che restavano fuori "
     "per il divario segnalato dal giro 9.",
     "ticket 44 di `tema-prima`, giro 11"),
    ("Q_SOGLIA_ALTA_BROAD", 0.72, "DICHIARATO",
     "La soglia alta per i candidati il cui nome e' un concetto LARGO (`largo_nudo`): il tetto "
     "vecchio, invariato. Ticket 44 di tema-prima, giro 11.",
     "ticket 44 di `tema-prima`, giro 11"),
    ("F_ANIM_PRE_TAGLIO", True, "DICHIARATO",
     "TICKET 44 (G11-3): la maschera di formato (genre 16 fuori dalle righe che non dichiarano "
     "animazione) si applica PRIMA del taglio dei titoli e di L*, non dopo: nel giro 10 le righe "
     "live-action perdevano i titoli anime in testa al filtro della finestra 12 e morivano sotto "
     "RIGA_LEN_MIN=8 per fame di candidati.",
     "ticket 44 di `tema-prima`, giro 11"),
    ("CANCELLO_FINALE_ATTIVO", True, "DICHIARATO",
     "Il cancello finale sui titoli serviti (ticket 35): un solo posto, dopo firma, L*, "
     "diversificazione e ordinamento, che applica overlap@5, overlap@12, OverlapCoefficient@12 e "
     "RBO@20 con Exclusive Peeling. Spento: torna il dedup del solo pool (righe servite non "
     "filtrate — la configurazione del giro 7, 26 coppie con overlap@12 > 2).",
     "ticket 35 di `tema-prima`, giro 8"),
    ("LUNGHEZZA_OTTIMA_ATTIVA", True, "DICHIARATO",
     "La finestra 12 rigida e' sostituita dalla scelta del prefisso ottimo L* (ticket 34). Spento: "
     "torna `filtra_finestra_12` (8 veri su 12, 0 FALSE, 4 ignoti al massimo).",
     "ticket 34 di `tema-prima`, giro 8"),
    ("PEELING_ATTIVO", True, "DICHIARATO",
     "Exclusive Peeling nel cancello finale (ticket 35): quando due righe collidono si sottraggono "
     "i top-12 gia' presi e la seconda resta se conserva L* >= 8 e il 65% della rilevanza. Spento: "
     "la riga che collide si scarta e basta.",
     "ticket 35 di `tema-prima`, giro 8"),
    ("PROFILE_LIFT_BETA", 0.20, "DICHIARATO",
     "Esponente del Profile Lift (ticket 36): `score *= ((r_profilo + eps)/(r_globale + eps)) ** "
     "beta` sui soli titoli che hanno superato il predicato a firma. `r_globale` e' il PageRank "
     "della transizione con restart uniforme, precalcolato in `data/pagerank-globale.npy`.",
     "ticket 36 di `tema-prima`, giro 8"),
    ("PROFILE_LIFT_ATTIVO", False, "MISURATO",
     "Interruttore del Profile Lift (ticket 36). **SPENTO PER DEFAULT**: misurato sul banco, il "
     "lift costa righe (91 -> 97 su 6 profili con l'interruttore spento, +6,6%) perche' la "
     "modulazione cambia i punteggi della testa e la testa che ne esce non conferma piu' il nome "
     "in 6 righe su 91; l'accettazione del ticket chiede «pool e righe servite invariate (+-2%)». "
     "L'artefatto `pagerank-globale.npy` e il codice restano, verificati dai test: si accende con "
     "PROFILE_LIFT_ATTIVO=True quando il cancello del nome sara' indipendente dai punteggi.",
     ".scratch/tema-prima/abl_g8b.py, giro 8"),
    # --- TICKET 40 (giro 10) -----------------------------------------------------------------
    ("STRUTT_BLUEPRINT_ATTIVI", True, "DICHIARATO",
     "I blueprint strutturali (`X_struct`: studi, registi): proiettano i semi sui concetti di "
     "fatto e creano righe anche senza keyword condivise. Ticket 40 di tema-prima, giro 10.",
     "ticket 40 di tema-prima, giro 10"),
    ("STRUTT_MIN_SEMI", 2, "DICHIARATO",
     "Semi minimi (di cui almeno uno non library) perche' un concetto strutturale generi un "
     "blueprint. Ticket 40 di tema-prima, giro 10.",
     "ticket 40 di tema-prima, giro 10"),
    ("STRUTT_BACINO_MIN", 25, "DICHIARATO",
     "Bacino minimo di titoli nel medium perche' un concetto strutturale generi un blueprint.",
     "ticket 40 di tema-prima, giro 10"),
    ("STRUTT_BLUEPRINT_MAX", 12, "DICHIARATO",
     "Tetto di blueprint strutturali per chiamata (in aggiunta ai blueprint keyword).",
     "ticket 40 di tema-prima, giro 10"),
    ("STRUTT_SINGOLO_LOVED", True, "DICHIARATO",
     "Un seme `loved` su un concetto strutturale specifico (bacino <= STRUTT_SINGOLO_LOVED_BACINO_MAX) "
     "puo' generare un blueprint da solo. Ticket 40 di tema-prima, giro 10.",
     "ticket 40 di tema-prima, giro 10"),
    # --- TICKET 49 (G13-3, giro 13) -----------------------------------------------------------
    ("STRUTT_MIN_SEMI_ADATTIVO", True, "DICHIARATO",
     "TICKET 49 (G13-3) — `min_semi` ADATTIVO sul bacino del concetto strutturale: 2 semi se il "
     "bacino e' <= STRUTT_BACINO_SOGLIA_BASSA, 3 se <= STRUTT_BACINO_SOGLIA_MEDIA, 4 sopra. Un "
     "concetto largo acceso da 1-2 semi casuali era la causa del blocco P01-08 (59,5% BUONE). "
     "Spento (leva di rollback): torna il minimo fisso STRUTT_MIN_SEMI.",
     "ticket 49 di `tema-prima`, giro 13"),
    ("STRUTT_BACINO_SOGLIA_BASSA", 500, "DICHIARATO",
     "TICKET 49 (G13-3) — primo scalino del bacino per `min_semi` adattivo: fino a 500 titoli nel "
     "medium bastano STRUTT_MIN_SEMI_BACINO_BASSO semi (di cui STRUTT_MIN_NON_LIBRARY_BASSO non "
     "`library`).",
     "ticket 49 di `tema-prima`, giro 13"),
    ("STRUTT_BACINO_SOGLIA_MEDIA", 2000, "DICHIARATO",
     "TICKET 49 (G13-3) — secondo scalino del bacino: fino a 2000 titoli servono "
     "STRUTT_MIN_SEMI_BACINO_MEDIO semi (di cui STRUTT_MIN_NON_LIBRARY non `library`).",
     "ticket 49 di `tema-prima`, giro 13"),
    ("STRUTT_MIN_SEMI_BACINO_BASSO", 2, "DICHIARATO",
     "TICKET 49 (G13-3) — semi minimi per un concetto strutturale con bacino <= "
     "STRUTT_BACINO_SOGLIA_BASSA.",
     "ticket 49 di `tema-prima`, giro 13"),
    ("STRUTT_MIN_SEMI_BACINO_MEDIO", 3, "DICHIARATO",
     "TICKET 49 (G13-3) — semi minimi per un concetto strutturale con "
     "STRUTT_BACINO_SOGLIA_BASSA < bacino <= STRUTT_BACINO_SOGLIA_MEDIA.",
     "ticket 49 di `tema-prima`, giro 13"),
    ("STRUTT_MIN_SEMI_BACINO_ALTO", 4, "DICHIARATO",
     "TICKET 49 (G13-3) — semi minimi per un concetto strutturale con bacino > "
     "STRUTT_BACINO_SOGLIA_MEDIA (Western, Film di guerra, Commedie horror: i contenitori larghi).",
     "ticket 49 di `tema-prima`, giro 13"),
    ("STRUTT_MIN_NON_LIBRARY", 2, "DICHIARATO",
     "TICKET 49 (G13-3) — quanti dei semi che accendono un concetto strutturale devono essere non "
     "`library` quando il minimo e' >= 3. Con `library` il segnale e' solo presenza in libreria, "
     "non un giudizio.",
     "ticket 49 di `tema-prima`, giro 13"),
    ("STRUTT_SINGOLO_LOVED_BACINO_MAX", 300, "DICHIARATO",
     "TICKET 49 (G13-3) — un singolo seme `loved` puo' accendere da solo un concetto strutturale "
     "solo se il bacino e' <= 300 titoli (studi-autore tipo Ghibli/Pixar); era 1200, che apriva "
     "«Boys' Love» da un film (P07/P08).",
     "ticket 49 di `tema-prima`, giro 13"),
    ("STRUTT_SEMI_STESSO_MEDIUM", True, "DICHIARATO",
     "TICKET 49 (G13-3) — i semi che proiettano su `X_struct` devono essere dello STESSO medium del "
     "blueprint: una riga di serie non nasce da 1-2 film (P07/P08 «Storie lesbiche» da *Carol*).",
     "ticket 49 di `tema-prima`, giro 13"),
    # --- TICKET 38/39 (giro 10) -------------------------------------------------------------
    ("FACCETTE_ERA_ATTIVE", False, "DICHIARATO",
     "Le faccette temporali (anni '80/'90/2000/2010, recenti) sui concetti saturi: spente. I "
     "valutatori le bocciano sia come VAGHE sia come SBAGLIATE. Restano le faccette di tono. "
     "Ticket 38.4 di tema-prima, giro 10.",
     "ticket 38 di tema-prima, giro 10"),
    ("L_OTT_MAX_UNKNOWN_TOP5", 0, "DICHIARATO",
     "Quanti titoli IGNOTI sono ammessi nei primi 5 titoli serviti: 0. Ticket 38.3 di tema-prima, "
     "giro 10.",
     "ticket 38 di tema-prima, giro 10"),
    ("L_OTT_MAX_UNKNOWN_HEAD", 1, "DICHIARATO",
     "Quanti titoli IGNOTI sono ammessi nei primi min(L*,12) titoli serviti: 1 (era 4/12 "
     "proporzionale). Ticket 38.3 di tema-prima, giro 10.",
     "ticket 38 di tema-prima, giro 10"),
    ("TESTA_MAX_PREFISSO", 2, "DICHIARATO",
     "Massimo numero di titoli con lo stesso prefisso significativo (2 parole) nei primi 12 di "
     "una riga non-saga: 2 (Barbie, Batman non monopolizzano). Ticket 38.6 di tema-prima, giro 10.",
     "ticket 38 di tema-prima, giro 10"),
    ("TESTA_MAX_STUDIO", 5, "DICHIARATO",
     "Massimo numero di titoli dello stesso studio (prime 2 company) nei primi 12 di una riga "
     "non-studio: 5 (40%). Ticket 38.6 di tema-prima, giro 10.",
     "ticket 38 di tema-prima, giro 10"),
    ("GATE_NOMI_ATTIVO", True, "DICHIARATO",
     "Gate «un nome canonico / una famiglia per profilo» (ticket 39): 0 chiavi canoniche "
     "duplicate nello stesso profilo (film+serie), max 1 riga per famiglia per medium, max 2 "
     "per famiglia nel profilo.",
     "ticket 39 di tema-prima, giro 10"),
    ("STRATO_DA_TESTA", True, "DICHIARATO",
     "TICKET 43 — la definizione UNICA di strato (`tassonomia.strato_riga`): `sh.anime` si scrive "
     "dalla testa servita (>= FORMATO_PREFISSO_QUOTA dei primi RIGA_TESTA_N titoli), non dai semi, "
     "e la nomina legge quello stesso booleano. Spento: torna lo strato dai semi (leva di "
     "rollback dichiarata).",
     "ticket 43 di `tema-prima`, giro 11"),
    ("ORFANI_STADIO_A", True, "DICHIARATO",
     "TICKET 45 (G11-4) — STADIO A: un seme orfano `loved`/`liked` che il NOME di una riga gia' "
     "servita conferma viene ASSORBITO in quella riga (la riga si ri-cammina col seme in piu' e "
     "la testa si ri-verifica: 0 FALSE / 0 IGNOTI nei primi 5, >= RIGA_LEN_MIN titoli).",
     "ticket 45 di `tema-prima`, giro 11"),
    ("ORFANI_ASSORBIMENTO", 6, "DICHIARATO",
     "Quanti semi orfani al massimo si assorbono in righe esistenti per chiamata (Stadio A). "
     "TICKET 50 (G13-4): era 2 (ticket 45). L'assorbimento «struttura ok» non ri-cammina la riga "
     "(il seme entra solo in `semi_membri`, 0 intrusi nei titoli serviti), e con il tetto a 2 il "
     "seme *Overlord* (terzo orfano per priorita') non veniva mai raggiunto.",
     "ticket 45 di `tema-prima`, giro 11; alzato dal ticket 50, giro 13"),
    ("ORFANI_STADIO_A_PLAYS_MIN", 10.0, "DICHIARATO",
     "TICKET 50 (G13-4) — un seme `watched` entra fra i candidati dello Stadio A solo con almeno "
     "questi replay (prima lo Stadio A guardava solo `loved`/`liked`: *Overlord* con 47 play era "
     "orfano per costruzione). Gli stadi A del ticket 45 restano invariati.",
     "ticket 50 di `tema-prima`, giro 13"),
    ("ORFANI_STADIO_A_VICINI_TOP12", 4, "DICHIARATO",
     "TICKET 50 (G13-4) — Stadio A corretto: un seme orfano che il nome della riga NON conferma "
     "(tag TMDB mancante: *Overlord* senza `isekai`) ma la cui STRUTTURA e' compatibile entra "
     "nella riga solo in `semi_membri` se ha almeno questi vicini diretti in `W_aff` fra i primi "
     "12 titoli della riga — copertura senza toccare i titoli serviti.",
     "ticket 50 di `tema-prima`, giro 13"),
    ("ORFANI_STADIO_A_VICINI_LOVED", 1, "DICHIARATO",
     "TICKET 58 (G20) — un seme `loved` orfano su un NOME COMPOSTO `A · B` entra in "
     "`semi_membri` (peso 0 nel restart) se conferma ALMENO UNA parte del nome e ha almeno "
     "questo numero di vicini diretti fra i primi 12 titoli della riga (*Witch Hat Atelier* -> "
     "`Magia` di «Isekai · Magia»).",
     "ticket 58 di `tema-prima`, giro 20"),
    ("ORFANI_BRIDGE_XSTRUCT", True, "DICHIARATO",
     "TICKET 45 — STADIO B: il raggruppamento dei semi orfani usa anche le colonne di `X_struct` "
     "tematica (due orfani nello stesso concetto = una riga col nome del concetto).",
     "ticket 45 di `tema-prima`, giro 11"),
    ("ORFANI_STADIO_C", True, "DICHIARATO",
     "TICKET 45 — STADIO C: la riga da UN seme resta ammessa solo per concetti specifici "
     "(clausola CNF o X_struct tematica): mai paesi/luoghi (ROLE_AMBIENTAZIONE), mai studi o "
     "registi, mai fallback.",
     "ticket 45 di `tema-prima`, giro 11"),
    ("ORFANI_STADIO_C_LIFT", 8.0, "DICHIARATO",
     "Il lift minimo che un concetto deve avere perche' un seme ORFANO SOLO gli dedichi una riga "
     "(Stadio C, ticket 45): 8x, contro il 5x del naming normale.",
     "ticket 45 di `tema-prima`, giro 11"),
    ("STRUTT_CONCEPT_NAMING", True, "DICHIARATO",
     "I blueprint di `X_struct` (ticket 43) prendono il NOME dal loro concetto (Paese x Genere,"
     " Genere x Genere) invece che da una voce di tassonomia provata da studio/regista: e' il"
     " concetto stesso a essere verificato sulla testa, con il suo predicato.",
     "ticket 43 di tema-prima, giro 11"),
    ("PERCHE_VIETATO_SOPRA_SEMI", 15, "DICHIARATO",
     "REGOLA G3 (ticket 42, G11-1): su un profilo con >= 15 semi non si emette MAI il fallback "
     "«Altri come X» / «Perche' hai visto X». Sul banco del giro 10 erano 3 righe servite "
     "(P04, P12, P26 — una sola per profilo), tutte su profili da 77-179 semi, e due delle tre "
     "erano anche VAGHE in cieco.",
     "ticket 42 di tema-prima, giro 11"),
]

# La tabella pubblica i nomi: cosi' non possono divergere da essa.
for _nome, _valore, _stato, _perche, _dove in SCHEDA:
    globals()[_nome] = _valore

# ALIAS DEPRECATI (una release, ticket 09). `CLUSTERING_PROVA_TEMA` e' il vecchio nome di
# `RIGHE_DA_TEMA`: resta leggibile perche' un compose o uno script che lo imposta a False deve
# continuare a spegnere veto e guardia, ma NON e' nella tabella (non e' un parametro di prodotto).
# `None` = «non impostato»: `_param` lo tratta come assente e vale `RIGHE_DA_TEMA`.
CLUSTERING_PROVA_TEMA: bool | None = None


def stato_di(nome):
    for n, v, s, p, d in SCHEDA:
        if n == nome:
            return s
    raise KeyError(nome)


def da_rivedere():
    """Gli iperparametri INVENTATI: la lista delle cose da sistemare per prime."""
    return [(n, v, d) for n, v, s, _p, d in SCHEDA if s.startswith("INVENTATO")]


def impronta():
    """L'IMPRONTA DELLA RICETTA: cambia se cambia qualunque iperparametro di questa tabella.

    Serve nella chiave della cache delle liste. Senza, cambiare un valore (per esempio
    `MONDI_DIVERSI_SOGLIA_FASCIA`) continuerebbe a servire liste costruite coi valori vecchi — **in
    silenzio**, e senza che niente vada in errore. E' **la stessa trappola della partizione** (l'artefatto
    e il parametro che si disallineano), e si chiude allo stesso modo: con un'impronta.
    """
    import hashlib
    import json
    grezzo = json.dumps([[n, str(v), s] for n, v, s, _p, _d in SCHEDA], sort_keys=True)
    return hashlib.sha256(grezzo.encode()).hexdigest()[:16]


if __name__ == "__main__":
    print("=" * 104)
    print("GLI IPERPARAMETRI DEL MECCANISMO — valore, stato, perche'")
    print("=" * 104)
    for nome, val, stato, perche, dove in SCHEDA:
        print(f"\n  {nome} = {val!r}")
        print(f"    [{stato}]  ({dove})")
        for riga in perche.split(". "):
            if riga.strip():
                print(f"      {riga.strip().rstrip('.')}.")
    print("\n" + "=" * 104)
    print("  MISURATO   = c'e' un arbitro che l'ha deciso: non si tocca senza rifare la misura")
    print("  DICHIARATO = scelta di prodotto: si cambia con una decisione, non con un test")
    print("  INVENTATO  = messo a mano senza misura: e' la prima cosa da rivedere")
    print("=" * 104)
    print("\n  DA RIVEDERE:")
    for n, v, d in da_rivedere():
        print(f"    · {n} = {v!r}  ({d})")
