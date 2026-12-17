# Brief — review 2A: i numeri del giro 2 sono veri, e l'accettazione mancata è spiegata davvero?

## Goal

Verificare riga per riga le affermazioni del report del giro 2 (run `b724c98b`), perché il giro 1
aveva tre numeri falsi e questa volta la decisione di deployare dipende da due accettazioni
**mancate** che il report spiega con una causa (il numero di cluster nominabili) e non con un errore.

## Dove

Repo `C:/Users/gabri/APP/YACA` (Windows, `bash`, **`py -3`**). Working tree **non committato**: giro 1 +
giro 2 sopra. Report da verificare:
`C:/Users/gabri/.herdr/slaves/reports/b724c98b-3fc2-4721-9cce-2dad408fb652.md` (553 righe: leggilo
tutto).
Contesto dei giri precedenti: `issue/01-13`, `report 384dc0e5` (giro 1), `review 1c71a788` (review A
giro 1), `review 09a54176` (review B giro 1).

Env **giuste** (le `YACA_ASSI_CANONE_PATH`/`YACA_KW_TFIDF_DIR` sono no-op: review B giro 1, D10):

```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```

Dump pronti in `.scratch/tema-prima/`: `dump-prima.json`, `dump-dopo.json` (giro 1), `dump-t07c.json`
(giro 2, stato finale), `dump-flag-off.json`, `reale-fix.json`. `misura.py --analizza/--confronta`
rigenera le tabelle in secondi: usa i dump, rifai una passata solo per un controllo a campione.

## Cosa verificare

1. **La tabella §1**: righe 720, 18,0/profilo, 5 profili sotto 12, min 8, nominate/cluster 100%,
   tema in 3 dei 5 = 96,5%, nome diverso dal tema 0, casi A/B/D 0/0/0, mini 4,3, coppie <6 = 9/77,
   tempo 1,97 s. Ognuno con il comando. In particolare il **96,5%**: quale definizione usa il dump, e
   con la definizione "il tema che dà il nome" (non "uno qualunque") quanto vale? Il giro 1 era stato
   criticato esattamente per questo: se il numero è ancora definition-dependent, va detto.
2. **§08.2, la spiegazione dei 5 profili**: il report dice che sono profili **di un solo medium** e che
   il tetto aritmetico è 6 + `MINIRIGHE_MAX` = 9, quindi 12 non è raggiungibile per costruzione.
   Verificalo sui dati: quei 5 profili hanno davvero 0-2 semi nel secondo medium? E il pavimento
   scatta davvero (i log citati)? Se la spiegazione regge, l'accettazione del ticket 08 va riscritta
   (il ticket chiedeva 12 righe a profilo senza sapere che il profilo può essere mono-medium).
3. **§07.3, la diagnosi dei film**: le tre letture del veto danno gli stessi numeri (5/2 film), e il
   limite è la copertura della mappa. Rifai la misura con `.scratch/tema-prima/var_veto.py` su un
   sottoinsieme, e verifica in particolare la frase «`Chien 51` ha `artificial intelligence (a.i.)` e
   *Figli dell'intelligenza artificiale* no»: è la base del perché la riparazione delle chiavi morte
   non basta. Se è falsa, la diagnosi va rifatta.
4. **La tabella delle dodici righe buone storiche** (§07.3): quattro senza sostituto (*Dark fantasy*,
   *Animazione d'autore*, *Neo-noir*, *Supereroi*). È vero che non ci sono righe che li sostituiscono,
   o ci sono con un altro nome? Controlla `reale-fix.json` e il dump.
5. **§09 flag**: `RIGHE_DA_TEMA=False` dà 922 righe e 58,6% nominate. Verifica che il flag **non**
   tocchi il diritto al nome (una riga con tema deve restare nominata) e che l'alias deprecato funzioni.
6. **§10 mappa**: 365 voci, 0 chiavi fuori vocabolario, 0 doppioni, 0 token morti in
   `TASSONOMIA_36`. Verifica con lo script della review A giro 1 (`.scratch/tema-prima/reviewA/`) o uno
   tuo. Controlla anche che le etichette **non** siano state cambiate di nascosto (il report dice che
   la tabella «discutibili» è solo proposta) e che `gay youth` sia l'unico refuso corretto.
7. **§12 le rimozioni**: `nomina_da_keyword_stabile`, `nomina_da_keyword`, `_copertura_e_specificita`,
   `precalcola_bg_keyword_per_fascia`, `bg_per_fascia`, 5 `NAMING_KW_*`. Verifica che nessuno di questi
   avesse un chiamante di produzione (git grep su `services/` e su `src/`, il JS potrebbe chiamarli per
   nome) e che i test rimossi (2) non fossero l'unica difesa di un invariante.
8. **La correzione non richiesta di `servizio.py`** (§0/D10): il report dice che `KW_TFIDF_PATH` veniva
   catturato all'import e che con la env giusta un test **falliva** (`/health` diceva `present: true` su
   una cartella inesistente). Verifica: è una correzione giusta? Cambia il comportamento in produzione
   (dove `KW_TFIDF_DIR` è impostata nel compose)? Rischia di rompere l'avvio se la variabile manca?
9. **La coerenza aritmetica di tutto il report**: 720 = nominate+mini? 18,0 = 720/40? Le percentuali dei
   gruppi congrui/misti/random tornano? Il report ha una tabella con 6 righe di «esito ✗»: sono davvero
   6 o qualcuna è ⚠︎?

## Regole

- **Non modificare il codice di produzione.** Script tuoi in `.scratch/tema-prima/review2A/`.
- Niente commit, deploy, SSH.
- Ogni numero con il comando accanto.

## Cosa riportare

Per i punti 1-9: CONFERMATO / SMENTITO / NON VERIFICABILE, il numero misurato, il comando. In fondo: le
affermazioni **non verificabili** e perché; e le **tre** acceptances che andrebbero riscritte nei ticket
perché erano ambigue o aritmeticamente impossibili.
