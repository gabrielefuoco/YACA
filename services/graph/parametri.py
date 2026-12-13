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
    ("NAMING_KW_TOP_TITOLI", 8, "DICHIARATO (corretto su E09)",
     "Numero di titoli in testa alla riga ispezionati dalla Regola 1 del naming (Ticket 07 / E09): "
     "portato da 20 a 8 perche' su Stremio l'utente vede i primi 5-8 titoli in testa e contarli su 20 "
     "faceva leggere la coda (es. 'Marvel · Dal fumetto' su righe con titoli di testa non Marvel).",
     "services/graph/etichette_kw.py"),
    ("NAMING_KW_COPERTURA_MIN", 0.30, "DICHIARATO",
     "Quota minima dei primi titoli della riga che devono condividere una keyword in mappa "
     "perche' la Regola 1 emetta il nome (Ticket 07); sotto questa soglia si astiene. "
     "Vale per le keyword che hanno evidenza da ENTRAMBE le fonti (semi + titoli serviti, E40).",
     "services/graph/etichette_kw.py"),
    ("NAMING_KW_COPERTURA_TITOLI", 0.40, "DICHIARATO",
     "Quota minima dei primi titoli SERVIITI che devono condividere una keyword in mappa quando "
     "quella keyword NON compare in nessun seme della riga (E40): l'evidenza viene da una sola "
     "fonte, quindi la soglia e' piu' alta di `NAMING_KW_COPERTURA_MIN`. Prima di E40 la regola "
     "pretendeva 50% + lift 4.0, e le righe tematiche con keyword fuori dai semi restavano "
     "«Perché hai visto X».",
     "services/graph/etichette_kw.py"),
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
    ("NAMING_KW_TITOLI_MIN", 3, "DICHIARATO",
     "Numero minimo assoluto di titoli in testa con la keyword condivisa per la Regola 1 "
     "(Ticket 07): evita etichette da righe cortissime o coincidenze su 1-2 titoli.",
     "services/graph/etichette_kw.py"),
    ("NAMING_KW_SECONDA_RAPPORTO", 0.50, "DICHIARATO",
     "Rapporto minimo score_2 / score_1 (copertura pesata per IDF) per includere una seconda "
     "keyword nel nome composto della Regola 1 (Ticket 07): se la prima domina nettamente "
     "(es. 3d animation al 75% contro sequel al 30%), il nome resta singolo.",
     "services/graph/etichette_kw.py"),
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
     "comunita' di Leiden con partizione CPM. Leiden assegna OGNI nodo a una comunita', quindi i semi "
     "isolati spariscono per costruzione; CPM e non RB perche' in RB il termine di risoluzione dipende "
     "dalla densita' del grafo e due profili diversi non sarebbero confrontabili.",
     "services/graph/interessi.py"),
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
    ("MMR_GAMMA", 0.30, "DICHIARATO",
     "Peso della penalita' di ridondanza RBO rispetto agli ultimi 2 slot piazzati nell'ordinamento "
     "Utility-MMR degli scaffali (Ticket 05 / §B.8).",
     "services/graph/interessi.py"),
]

# La tabella pubblica i nomi: cosi' non possono divergere da essa.
for _nome, _valore, _stato, _perche, _dove in SCHEDA:
    globals()[_nome] = _valore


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
