"""parametri.py â€” GLI IPERPARAMETRI DEL MECCANISMO, in un posto solo.

Perche' esiste. In una sessione di lavoro si prendono decine di decisioni numeriche, e senza un posto
dove vivono succede questo: la prossima volta non si sa piu' **quali sono scelte di prodotto, quali
sono misurate, e quali sono state inventate di fretta**.

**La tabella qui sotto e' la fonte unica.** I nomi dei parametri nascono da lei (l'ultima riga del
modulo li pubblica come costanti), quindi non possono divergere: se un numero va cambiato, si cambia
qui e basta.

Tre stati, e sono la cosa piu' importante di questo file:

  Â· **MISURATO**   c'e' un arbitro che l'ha deciso. Non si tocca senza rifare la misura.
  Â· **DICHIARATO** scelta di prodotto. Si cambia con una decisione, non con un test.
  Â· **INVENTATO**  messo a mano senza misura. **E' la prima cosa da rivedere.**

    python graph/parametri.py          # stampa la tabella
"""
import os

# # nome, valore, stato, perche', dove
#
# ATTENZIONE, e questa nota sta qui perche' l'errore e' stato fatto TRE volte in una sera: **niente
# stringhe multi-riga dentro questa tabella**. Sono tuple: una stringa spezzata su due righe senza
# concatenazione esplicita e' un SyntaxError, e il file non si carica piu' â€” quindi non falliscono solo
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
     "NON esiste una soglia per dire quali mondi sono Â«accesiÂ». Una storia CASUALE della stessa "
     "lunghezza ne accende PIU' di una vera, a ogni soglia (0,9x costante): Â«quanti mondi si accendonoÂ» "
     "misura la lunghezza della storia, non il gusto. Il numero di liste lo decide chi invoca.",
     "measure/soglia.py"),

    # ---------------------------------------------------------------- semi
    ("PESO_FILM_MAX", 3.0, "DICHIARATO",
     "Tetto del peso di un film (sul numero di ri-visioni): Â«i plays vanno limitatiÂ». La misura che lo "
     "sostiene e' l'EQUILIBRIO, non il lift: con il cap a 20, a un utente di soli film le serie "
     "prendevano il 67% del peso del seme (fino all'85%); con la specifica, il 31%.",
     "measure/equilibrio.py (253 utenti)"),
    ("PESO_TIPO", {"loved": 3.0, "liked": 2.0, "library": 1.0, "watched": 1.0}, "DICHIARATO",
     "IL MOLTIPLICATORE DEL TIPO DI SEGNALE. Fino a ieri il motore conosceva UN SOLO tipo â€” Â«vistoÂ», "
     "pesato con le ri-visioni â€” e buttava via i segnali espliciti, che sono i piu' forti: un Â«loveÂ» e' "
     "l'utente che DICE una cosa, non che la fa. Il prodotto ne distingue quattro "
     "(SEED_SIGNAL_LIMITS = loved, liked, watched, library) e li usa gia'. "
     "Ticket 02 porta library a 1.0: una lista di desideri non e' un gusto, e non deve pesare piu' di "
     "un film visto. Inoltre i titoli in watchlist entrano nei visti e vengono esclusi dall'output "
     "salvo ripescaggio controllato (max 2 per riga, r_indotta top 15% e VAVE >= 7.0).",
     "graph/camminata.py + parametri.py"),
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
     "Il peso minimo di una serie. Insieme a PESO_SERIE_FASCIA definisce Â«una serie di 100 episodi "
     "deve valere come 2/3 film, non come 100Â».", "measure/pesi.py"),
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
     "Sotto quanti titoli il profilo e' Â«freddoÂ» e serve il seme dai cataloghi. La misura dice che il "
     "segnale c'e' gia' da UN titolo (36,9x contro lo 0,6x di un titolo a caso), ma il proprietario "
     "sceglie piu' prudenza.", "measure/freddo.py"),

    # ---------------------------------------------------------------- semi dai cataloghi (i piu' deboli)
    ("CATALOGHI_MIN_RIPETIZIONI", 2, "MISURATO VUOTO, PER PROGETTO",
     "Â«Titoli presenti in piu' di un catalogoÂ». Misurato sulla famiglia Â«RegistiÂ» (11 cataloghi, "
     "measure/cataloghi.py): 0 titoli su 220 in piu' di uno, sovrapposizione mediana fra coppie 0. "
     "NOTA DEL PROPRIETARIO: la disgiunzione e' il risultato di un suo lavoro di CURATELA â€” i cataloghi "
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
     "Obiettivo minimo di titoli per la riga Â«il tuo mondoÂ» (Ticket 40). "
     "La riga non sceglie un mondo solo: accumula dal mondo del profilo in poi, "
     "in ordine di attivazione modulata, finche' non raggiunge almeno questo numero "
     "di titoli non visti (o i mondi finiscono). I mondi successivi al primo devono "
     "avere almeno MIN_TITOLI_MONDO titoli non visti.",
     "services/graph/motore.py"),
    ("IL_TUO_MONDO_MASSA_TARGET", 0.80, "DICHIARATO",
     "Quota minima di massa delle bolle accese coperte per il bacino di Â«il tuo mondoÂ» (Ticket 03).",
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
     "Quanti semi recenti servono perche' esista la riga Â«sul filo delle tue ultime visioniÂ» (Ticket 07). "
     "Sotto questa soglia la riga NON sparisce in silenzio: si dichiara vuota, col motivo e il numero di "
     "semi recenti. La recenza vale come SELEZIONE, non come peso: vedi NIENTE_RECENZA e NIENTE_BOOST, "
     "entrambi misurati.",
     "services/graph/motore.py"),
    ("ULTIME_VISIONI_BOLLE_MAX", 4, "DICHIARATO",
     "Tetto di bolle-seme nel bacino della seconda camminata (Ticket 07). Il ticket dice Â«top 3-4 bolle "
     "accese da quella diffusioneÂ»: il bacino appiattito del Ticket 03 si ferma qui invece di allargarsi "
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
     "Quanti titoli-seme porta il titolo parlante di un micro-cluster (Ticket 08): Â«PerchÃ© hai amato X e YÂ». "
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
     "Quante sovrapposizioni al massimo sono ammesse fra Â«il tuo mondoÂ» e i micro-cluster nel waterfall "
     "(Ticket 11). Una soltanto, e solo in quella direzione: il titolo migliore del mondo intero non deve "
     "sparire dalla home perche' un filone l'ha preso prima â€” ma due sarebbero un doppione.",
     "services/graph/motore.py"),
    ("PUNTI_INCONTRO_VAVE_MIN", 6.8, "DICHIARATO",
     "Pavimento di voto medio per i Â«punti d'incontroÂ» fra due filoni (Ticket 09), piu' alto di quello "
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
    ("RARITA_GAMMA", 0.50, "MISURATO",
     "Esponente dell'auto-informazione nel punteggio: score = r * SI(i)**gamma * Q(i)**delta. SI e' -log2 "
     "della probabilita' di popolarita' (canon.auto_informazione), normalizzata in (0, 1] perche' possa "
     "solo ridurre, mai gonfiare; a gamma = 0 il comportamento e' identico a prima (multiplier 1). "
     "MISURATO DUE VOLTE, e la seconda misura ha CORRETTO la prima. "
     "(a) banco della CAMMINATA (20 posti per utente, banco4.py): gamma 0,75 era il ginocchio, recall "
     "3,12% -> 3,23% con delta 1,0. "
     "(b) banco degli SCAFFALI (320 posti per utente, il percorso servito vero, banco_scaffali2.py): con "
     "cap e passata residua attivi la curva e' piu' bassa e il ginocchio si sposta â€” gamma 0 -> recall "
     "22,29% Â· slot-testa 43%; gamma 0,50 -> 21,93% Â· 38%; gamma 0,75 con delta 0,5 -> 20,01% Â· 33%; "
     "gamma 0,75 con delta 1,0 -> 20,67% Â· 34%. Quindi 0,50 costa 0,36 punti (-1,6% relativo) e toglie "
     "5 punti di popolarita'; a 0,75 il prezzo triplica senza guadagno.",
     "banco: 100 utenti Trakt, banco_scaffali.py + banco_scaffali2.py"),
    ("RARITA_QUALITA_DELTA", 1.0, "MISURATO",
     "Esponente del termine di qualita' bayesiano gia' dichiarato (BAYESIAN_M/C, RANKING_BAYES_BASE/EXP): "
     "Q(i) = (bayes_i / 7,0) ** 1,5. Non e' un parametro nuovo inventato: e' la formula del ranking "
     "combinato che viveva in motore.py (V10) e che il percorso V46 servito aveva perso. Serve perche' la "
     "rarita' da sola non distingue 'poco votato perche' nuovo' da 'poco votato perche' brutto'. "
     "Griglia misurata (gamma, delta) -> recall@20 / quota top-5% / mediana VAVE del servito: "
     "(0;0) 3,12% / 57% / 7,70 Â· (0,75;0) 2,96% / 41% / 7,58 Â· (0,75;1) 3,23% / 51% / 7,90 Â· "
     "(1;1) 3,17% / 46% / 7,90. Il recall pesato per rarita' passa da 2,94% (base) a 3,09%.",
     "banco: 100 utenti Trakt, banco4.py"),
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
     "dello stesso regista**, quindi il cap non scatta mai. Non e' un campo vuoto â€” `DIR` e' popolato per "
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
     "p = 0,00 -> recall 20,67% Â· slot-testa 34%; p = 0,15 -> 20,47% Â· 35%; p = 0,30 -> 20,18% Â· 36%. "
     "La ragione e' quella che aveva gia' bocciato la normalizzazione per l'utente medio: la massa del "
     "profilo e' concentrata sul nucleo popolare, e mescolarla spinge verso quel nucleo. "
     "La leva resta nel codice (con PROFILO_GATE) perche' e' il canale del CROSS-MEDIUM, ma il valore "
     "servito e' 0. Il requisito Â«nessun seme va buttatoÂ» lo soddisfa la PASSATA RESIDUA, che a livello "
     "di banco VALE: 19,06% -> 20,67% di recall e 11,2 -> 13,4 righe servite (a densita' marginale piu' "
     "bassa, 36% di quella media: e' il prezzo di un ripiego).",
     "services/graph/interessi.py + runtime/engine.py + banco_scaffali.py"),
    ("PROFILO_GATE", 200, "DICHIARATO (da misurare)",
     "Quanti candidati di una riga il profilo puo' RIORDINARE. Il contributo del profilo non e' una "
     "somma di masse ma un riordino gated dentro il bacino che il cluster gia' propone: senza gate la "
     "somma lineare importava titoli da fuori l'interesse (misurato: nella riga Â«Animazione d'autoreÂ» "
     "entravano Â«Bac NordÂ» e Â«French ConnectionÂ», 3 titoli nuovi su 13 al 10% e 17 su 24 al 30%). "
     "Con 200 il profilo ha spazio per spostare l'ordine, non per sostituire la riga. 0 = nessun gate "
     "(somma su tutto il catalogo, sconsigliato).",
     "services/graph/runtime/engine.py"),
    ("DIVERSITA_CANDIDATI_EXTRA", 40, "DICHIARATO",
     "Quanti candidati in piu' chiede la camminata quando i cap anti-monopolio sono attivi: senza margine "
     "il cap scarta titoli e la riga esce corta, che e' peggio del monopolio. La riga servita resta di "
     "`cap` titoli: il margine serve solo a riempire gli slot che il cap ha liberato.",
     "services/graph/interessi.py"),
    ("RESIDUI_FLOOR", 2, "DICHIARATO",
     "Soglia minima di semi per la PASSATA RESIDUA: i semi che non entrano in nessun cluster servito "
     "vengono ri-clusterizzati con questa soglia piu' bassa. Il floor adattivo (min 4) li scartava; con 2 "
     "un interesse di due titoli puo' ancora diventare una riga. Non sostituisce `PROFILO_PESO`: quello "
     "li fa pesare sempre nel punteggio, questa li fa anche vedere.",
     "services/graph/interessi.py"),
    ("RESIDUI_JACCARD_ACCORPA", 0.40, "DICHIARATO",
     "Se la riga residua ha il 40% o piu' dei suoi primi 20 titoli in comune con una riga gia' scelta, "
     "NON si serve: i suoi semi vengono accorpati a quella riga (sarebbe un doppione). La vicinanza si "
     "misura sui TITOLI RESTITUITI, non sull'affinita' dei semi: due semi lontani possono restituire le "
     "stesse cose, ed e' quello che conta per non duplicare.",
     "services/graph/interessi.py"),
    ("RESIDUI_MAX_RIGHE", 6, "DICHIARATO",
     "Tetto di righe che la passata residua puo' aggiungere: senza tetto un profilo frammentato "
     "riempirebbe la home di righe da due titoli.",
     "services/graph/interessi.py"),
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
     "{Robin Hood, Alex Cross} -> Â«Docufiction true crimeÂ» e {HotD, Wonder Man} -> Â«Sitcom animateÂ». "
     "Con il test binomiale calibrato del Ticket 07 (Â§E.16), su 2 membri 1/2 e' respinto dal test "
     "statistico (p_val >> alpha/N) e il valore torna a 2 per recuperare coppie coese come "
     "{Flow, Il robot selvaggio}.",
     "services/graph/tassonomia.py"),
    ("NAMING_KW_TOP_TITOLI", 20, "DICHIARATO",
     "Numero di titoli in testa alla riga ispezionati dalla Regola 1 del naming (Ticket 07): "
     "le keyword condivise si contano sui primi 20 titoli serviti dalla riga.",
     "services/graph/etichette_kw.py"),
    ("NAMING_KW_COPERTURA_MIN", 0.30, "DICHIARATO",
     "Quota minima dei primi titoli della riga che devono condividere una keyword in mappa "
     "perche' la Regola 1 emetta il nome (Ticket 07); sotto questa soglia si astiene.",
     "services/graph/etichette_kw.py"),
    ("NAMING_KW_TITOLI_MIN", 3, "DICHIARATO",
     "Numero minimo assoluto di titoli tra i primi 20 con la keyword condivisa per la Regola 1 "
     "(Ticket 07): evita etichette da righe cortissime o coincidenze su 1-2 titoli.",
     "services/graph/etichette_kw.py"),
    ("NAMING_KW_SECONDA_RAPPORTO", 0.50, "DICHIARATO",
     "Rapporto minimo score_2 / score_1 (copertura pesata per IDF) per includere una seconda "
     "keyword nel nome composto della Regola 1 (Ticket 07): se la prima domina nettamente "
     "(es. 3d animation al 75% contro sequel al 30%), il nome resta singolo.",
     "services/graph/etichette_kw.py"),
    ("TASSONOMIA_ALPHA_FWER", 0.05, "DICHIARATO",
     "Livello FWER del test binomiale della Regola 2 prima della correzione di Bonferroni "
     "sul numero di voci della tassonomia (alpha / N, Â§E.16 / Ticket 07).",
     "services/graph/tassonomia.py"),
    ("TASSONOMIA_MARGINE_MIN", 1.20, "DICHIARATO",
     "Rapporto minimo score_1 / score_2 fra la prima e la seconda voce tassonomica significativa "
     "nella Regola 2 (Â§E.16 / Ticket 07): sotto questa soglia c'e' ambiguita' e si astiene.",
     "services/graph/tassonomia.py"),
    ("TASSONOMIA_CONF_MIN", 0.80, "DICHIARATO",
     "Confidenza calibrata minima (1 - p_val * N) per emettere un nome nella Regola 2 "
     "(Â§E.17 / Ticket 07): deriva dall'asimmetria di costo ~4:1 tra nome falso e fallback.",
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
     "Voto medio minimo per la nicchia di qualita'. Il 90Â° percentile del catalogo e' 7,3, quindi 7,0 e' "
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
     "Offset sistematico dei voti TMDB delle serie rispetto ai film: ~0.3 (Ticket 05 / spec.md Â§4). "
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
     "Differenza minima fra due mondi perche' siano Â«diversiÂ»: |log(voti medi)| > 0,5 (un fattore ~1,65) "
     "oppure medium diverso. La distanza in HOP non serve: sulla mappa la mediana e' 3 e il massimo 5. "
     "Il criterio vero e' fascia x medium, ma la soglia e' inventata. E serve un GUARDIANO DELLA "
     "COERENZA: senza, un mondo Â«lontanoÂ» puo' essere un contenitore eterogeneo (misurato: Star Crystal, "
     "2016: Obama's America, Destructors, Fair Game, New York Doll nello stesso mondo).",
     "measure/liste.py"),
    ("USCITE_NUOVE_DAL", 2025, "DICHIARATO",
     "Da che anno un titolo e' Â«uscita nuovaÂ»: l'anno in corso e quello prima. La lista e' l'unico "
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
     "lineare e una fascia che RIORDINAVA i mondi â€” due comportamenti che il prodotto non ha â€” e le "
     "sue conclusioni descrivevano un motore che non esiste. Adesso: cozy pesato Jaccard 0,61, "
     "impegnativo pesato 0,67: cambiano ENTRAMBI, e la vecchia asimmetria (Â«il cozy cambia un terzo "
     "dei titoli, l'impegnativo NON cambia nienteÂ») era un artefatto. E la fascia non fa piu' crollare "
     "la copertura: canone -1 da' Jaccard 0,56 e 2,4% dell'oro (era 0,00 e 0,3%).",
     "measure/ricetta.py"),
    ("DELTA_FASCIA", 1.0, "MISURATO",
     "Di quanto lo slider `canone` sposta la finestra, in spazio LOGARITMICO dei voti: 1,0 = un fattore "
     "e (~2,7x). Calibrato su ricetta.py (60 utenti): modula l'attivazione preservando la copertura "
     "del futuro (nicchia 2,7%, popolare 1,9% vs base 2,6%) con Jaccard 0,56 (nicchia) e 0,37 (popolare) "
     "e liste piene (33 e 26 titoli). Valori inferiori sotto-modulano (0,25 da' Jac ~0,49), superiori "
     "degradano copertura e riempimento.",
     "measure/ricetta.py"),
    # TICKET 19 â€” I FLAG PER-TITOLO (gemelli dichiarati di `src/catalog/kidsModeFilters.js`).
    ("ADULTO_GENERI", "27,53,80", "DICHIARATO (gemello di kidsModeFilters.js)",
     "I generi che il prodotto chiama Â«adultoÂ»: Horror, Thriller, Crime. Sono gli stessi che il kids-mode "
     "toglie dalle richieste TMDB; il motore li usa per marcare i titoli PRIMA del taglio, invece di "
     "lasciare che il taglio a valle butti via la pagina. La parita' fra le due liste la prova "
     "scripts/qa/probe-ticket-19-flag.py.", "dataset"),
    ("ADULTO_KEYWORDS", "195669,9194,198385,356759,267122,360629,281741,256466,325693,155477,10292,284439,312898,361470,14964,9826,1849,10714,161919,11192,9964,204950,220192", "DICHIARATO (gemello di kidsModeFilters.js)",
     "Le keyword TMDB che marcano un titolo come adulto/violento (ecchi, hentai, porn, gore, ...). "
     "Identiche a quelle del kids-mode: due liste diverse vorrebbero dire scartare cose diverse da quelle "
     "che il prodotto chiama Â«adultoÂ».", "dataset"),
    ("ASSE_COZY_GENERI", "35,10751,10749,16", "DICHIARATO (curatela del proprietario)",
     "I generi dell'asse Â«cozyÂ»: commedia, famiglia, romantico, animazione. Lista PROVVISORIA scritta "
     "dall'autore per provare l'asse: la curatela vera e' del proprietario, e i generi sono la parte "
     "grossolana â€” le keyword sarebbero piu' fini.",
     "measure/ricetta.py"),
    ("ASSE_IMPEGNATIVO_GENERI", "99,36,10752", "DICHIARATO (curatela del proprietario)",
     "I generi dell'asse Â«impegnativoÂ»: documentario, storico, guerra. Provvisoria come sopra. NOTA: "
     "il genere Â«DrammaÂ» (18) e' stato ESCLUSO di proposito â€” copre meta' del catalogo e non "
     "filtra niente.",
     "measure/ricetta.py"),
    ("SAGHE_ROTTE_SU_SERIE", True, "MISURATO",
     "Le collezioni TMDB esistono solo per i film, quindi la lista Â«sagheÂ» e' VUOTA per i mondi "
     "televisivi (verificato su due utenti su due). O si costruisce diversamente, o non si propone.",
     "measure/liste.py"),
    ("PENALITA_ASSE_RETRIEVAL", 0.75, "MISURATO",
     "Fattore di penalizzazione per i filtri di retrieval su tono e complessitÃ : exp(-gamma * |slider| * dist). "
     "A slider=0 Ã¨ una no-op identica a oggi; a slider=+/-1 rimodula del 50-70% la composizione del top-20.",
     "services/graph/assi.py"),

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
     "banchi perche' il sottogruppo Â«utenti di soli filmÂ» e' minoritario: con 100 utenti ne restano 3, "
     "e la mediana non dice piu' niente.",
     "measure/equilibrio.py"),
    ("EQUILIBRIO_MIN_TITOLI", 20, "ANALISI",
     "Titoli minimi per entrare nella misura dell'equilibrio: piu' basso del banco (40) perche' qui "
     "interessa anche chi ha una storia sottile â€” ed e' proprio il caso sbilanciato.",
     "measure/equilibrio.py"),
    ("FILM_HEAVY_SOTTO", 0.30, "ANALISI",
     "Â«Utente di soli filmÂ» = meno del 30% di serie nella storia. Taglio di analisi, non regola.",
     "measure/equilibrio.py"),
    ("STORIA_CORTA_SOTTO", 60, "ANALISI",
     "Â«Storia cortaÂ» = meno di 60 titoli. Taglio di analisi, non regola.", "measure/equilibrio.py"),

    # ================================================================ I PARAMETRI DI COSTRUZIONE
    # Questi NON governano la camminata: governano gli step che PRODUCONO gli artefatti (`graph/steps/`).
    # Stavano cablati dentro gli script, e due di loro â€” la tassonomia dei token e i pesi per tipo â€”
    # erano scritti DUE VOLTE (`steps/05_centroidi_v3.py` e `collocator.py`): cambiarne uno solo li
    # disallineava in silenzio, senza crash e senza numeri che protestassero. E' il ticket 13.
    #
    # ATTENZIONE, e vale per chi legge fra un anno: cambiare uno di questi valori cambia l'impronta
    # della ricetta, quindi invalida l'artefatto del prodotto e il fixture della parita' â€” ed e' giusto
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
     "La risoluzione di Leiden. 200 e' la prova Â«bolle piu' piccoleÂ»: da qui vengono le 3.497 bolle "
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
     "Fisse e dichiarate, non una ricerca libera â€” cosi' il risultato e' riproducibile.",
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
     "QUESTO VALORE ERA SCRITTO IN DUE POSTI â€” qui in `steps/05_centroidi_v3.py` e in "
     "`collocator.py` come `PESI_TIPO` â€” e i due lati del coseno devono parlare la stessa lingua: "
     "cambiarlo in un posto solo non faceva fallire niente, faceva scivolare i punteggi. Genere e "
     "rete contano molto, casa e cast poco, registi in mezzo.",
     "steps/05_centroidi_v3.py + collocator.py"),
    ("COLLOCA_MARGINE", 1.0, "SCELTO",
     "Di quanto un film deve battere la migliore serie per vincere la collocazione: la regola del "
     "medium, misurata nel ticket 03 di `eterogeneo`.", "collocator.py"),
    ("COLLOCA_FATTORE_VOTI", 10.0, "SCELTO",
     "La regola dei voti: si guardano le bolle con mediana dentro [V/10, V*10]. Sceglie il PIANO "
     "prima della stanza â€” senza, *Il gladiatore II* atterrava in una bolla con mediana 89.",
     "collocator.py"),
    ("MAPPA_INTRA", 6, "SCELTO",
     "I vicini intra-medium di ogni bolla sulla mappa navigabile. Con MAPPA_CROSS fanno i 6+2 archi.",
     "steps/06_mappa.py"),
    ("MAPPA_CROSS", 2, "SCELTO",
     "I ponti verso l'altro medium, scelti per peso. Sono i 2 archi che l'artefatto del prodotto "
     "buttava via prima del 16/10/2026, e senza i quali la diffusione non attraversava mai il confine.",
     "steps/06_mappa.py"),
    # ---------------------------------------------------------------- clustering (Ticket 03)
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
    ("CLUSTERING_STAPLE_MAX_SEMI", 25, "DICHIARATO",
     "Valvola staple-diet split (abbassata da > 40 a > 25 semi): oltre questa soglia il cluster "
     "viene ri-partizionato tramite Correlation Clustering con theta alzato (Ticket 03, §A.5).",
     "services/graph/interessi.py"),
    ("CLUSTERING_STAPLE_DELTA_THETA", 0.05, "DICHIARATO",
     "Incremento ricorsivo di theta applicato nello staple-diet split (> 25 semi) al posto di "
     "bisect_cluster (Ticket 03, §A.5).",
     "services/graph/interessi.py"),
    ("CANONE_METADATI_VERSIONE", 2, "DICHIARATO",
     "Versione del formato metadati-canone.npz (1: base con VOT, VAVE, POP, ANNO, NEP, COZY, IMP; "
     "2: aggiunti array per-titolo COLL e DIR per anti-monopolio saga e regista, Ticket 18).",
     "services/graph/canon.py"),
    ("TASSONOMIA_MIN_MEMBRI", 2, "DICHIARATO (da misurare)",
     "Sotto questo numero di membri un cluster NON riceve un nome tassonomico: si usa il fallback "
     "«Perché hai visto X e Y». Il criterio della tassonomia è una COPERTURA MAGGIORITARIA (>= 50% dei "
     "membri con una keyword della voce), e su due membri una sola keyword di UN titolo fa il 50%: "
     "misurato sui profili reali, {Robin Hood, Alex Cross} diventava «Docufiction true crime» (keyword "
     "`serial killer` di Alex Cross) e {House of the Dragon, Wonder Man} diventava «Sitcom animate» "
     "(keyword `workplace comedy`), entrambi con confidenza piena. Con 3 membri la maggioranza richiede "
     "almeno due titoli d'accordo, che è il minimo per dire «un filone». Valore da confermare sul banco: "
     "la domanda giusta è «il nome resta giusto su 3 membri?», non «quanti nomi si perdono».",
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
    `MONDI_DIVERSI_SOGLIA_FASCIA`) continuerebbe a servire liste costruite coi valori vecchi â€” **in
    silenzio**, e senza che niente vada in errore. E' **la stessa trappola della partizione** (l'artefatto
    e il parametro che si disallineano), e si chiude allo stesso modo: con un'impronta.
    """
    import hashlib
    import json
    grezzo = json.dumps([[n, str(v), s] for n, v, s, _p, _d in SCHEDA], sort_keys=True)
    return hashlib.sha256(grezzo.encode()).hexdigest()[:16]


if __name__ == "__main__":
    print("=" * 104)
    print("GLI IPERPARAMETRI DEL MECCANISMO â€” valore, stato, perche'")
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
        print(f"    Â· {n} = {v!r}  ({d})")
