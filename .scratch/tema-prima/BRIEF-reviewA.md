# Brief — code review A: i ticket sono stati davvero eseguiti? i numeri sono veri?

## Goal (una frase)

Verificare, ticket per ticket, che le sei accettazioni di `.scratch/tema-prima/issues/` siano state
raggiunte **davvero** e che i numeri del report dello slave siano riproducibili — non giudicare il
disegno, giudicare se il lavoro è onesto.

## Contesto

Lo slave `tema` (run `384dc0e5`) ha eseguito i 6 ticket. Il suo report è
`C:/Users/gabri/.herdr/slaves/reports/384dc0e5-339a-4ebf-bef3-0a5dea471c88.md` (420 righe: leggilo
tutto, è la fonte delle affermazioni da verificare).

Codice: `C:/Users/gabri/APP/YACA` (Windows, `bash`, Python **`py -3`**). Il working tree **non è
committato**: 6 file modificati (`services/graph/{etichette_kw,interessi,parametri,tassonomia}.py` +
2 test). Lo slave ha salvato il codice pre-ticket in `.scratch/tema-prima/prima/*.py` e il proprio
stato finale in `.scratch/tema-prima/snapshot-dopo/*.py` (md5 verificato).

Env **obbligatorie** per qualunque misura (altrimenti si gira su `pota16` e i numeri non sono
confrontabili):

```bash
export YACA_TRANSIZIONE_PATH=services/graph/data/v46-transizione/pota100-lineare.npz
export YACA_VICINI_PATH=services/graph/data/v46-vicini100/vicini-top100.npz
export ASSI_CANONE_PATH=services/graph/data/assi-canone.npz
export KW_TFIDF_DIR=services/graph/data/kw-tfidf
```

I dump sono già fatti: `.scratch/tema-prima/dump-prima.json`, `dump-dopo.json`,
`dump-tema-{off,4,5,6}.json`. `py -3 .scratch/tema-prima/misura.py --analizza dump-dopo.json` e
`--confronta dump-prima.json dump-dopo.json` rigenerano tutte le tabelle **in secondi**: usa i dump,
non rifare le 10 minuti di passata se non per un controllo a campione.

## Cosa verificare (in ordine, con il numero in mano)

1. **La ricostruzione del "prima" è onesta?** Lo slave ha ricostruito lo stato pre-ticket come
   `git HEAD` + le modifiche preesistenti. Controlla: `git diff --stat` di
   `.scratch/tema-prima/prima/*.py` contro `HEAD` corrisponde a 18/25/11/30 righe (come dice il
   report)? Il baseline "prima" riproduce i numeri del brief (44% righe con nome, 23,5
   righe/profilo)? Se la ricostruzione è sbagliata, **tutte** le colonne "prima" della tabella e
   quindi il confronto sono da buttare.
2. **Ticket 01** — la mappa 61→372: campiona **40 voci** (le più usate nei dump, e in particolare le
   otto che lo slave stesso dichiara discutibili: `based on tv series`, `original video animation
   (ova)`, `vietnam war`, `carry on`, `step-sibling romance`, `male homosexuality`, `corn`, `mail`).
   Per ciascuna: è un tema o un incidente? è italiano, ≤32 caratteri, senza `&`? Esiste un'etichetta
   *sbagliata* (parola giusta, traduzione sbagliata)?
3. **Ticket 02** — il caso A a 0: la regola azzera le coppie senza keyword rara condivisa. Verifica
   sul codice che valga **per tutti** i percorsi (anche ibrido, lucchetto freddi, soccorso di
   catalogo, pre-merge saghe, vincolo collezione): cerca il punto in cui `S[i,j]` può essere
   riportato a >0 **dopo** l'azzeramento. Se ne trovi uno, il caso A non è chiuso per costruzione.
   Verifica anche che lo sweep (tema off / idf 4 / 5 / 6) sia riproducibile: `dump-tema-*.json`
   contiene davvero quelle config (guarda i parametri registrati nel dump, non fidarti dei nomi).
4. **Ticket 03** — il report **ammette** che il riordino da solo dà 38,6% invece dell'85% richiesto, e
   che il numero arriva dal ticket 05 che scarta le righe. Verifica che il 38,6% sia vero (rifallo su
   `dump-dopo` disattivando la guardia del 05 se possibile, o leggi il codice per confermare che il
   riordino sia quello descritto). Questa è l'accettazione **non raggiunta**: il report lo dice?
5. **Ticket 04** — "nome diverso dal tema: 0": verifica il controllo ufficiale. E verifica i 2 casi
   di deduplica che il report dichiara: sono davvero temi della riga o nomi rimasti appesi?
6. **Ticket 05** — le 13 voci con `firma` nuova: sono davvero 13? Il report dice "da 8 a 21 voci con
   firma su 47". Conta `firma` in `TASSONOMIA_36`. Poi verifica le 3 non-regressioni con un test tuo,
   oltre ai 3 dello slave.
7. **Ticket 06** — i dossier "prima" e "dopo" esistono (`.scratch/valutazione_sintetica/{prima,dopo}/`,
   40 file ciascuno)? Il "prima" contiene le righe coi nomi vecchi e il "dopo" quelle nuove? Sono
   coerenti con i dump?
8. **I numeri del report sono coerenti fra loro?** Cerca le incoerenze aritmetiche: 942 righe "prima"
   ma 838 di cluster + 104 mini = 942 ✅ (controlla); 562 = 374 + 188 ✅; il 66,4% con nome (562
   righe, 188 mini) = (374-1+188)/562? Le percentuali dei gruppi congrui/misti/random tornano con i
   totali?
9. **Il test rosso mancante**: il report dice che `test_i_metadati_riproducono_i_numeri_noti` non
   compare (sta in `tests/`, non `services/graph/`). Esegui `py -3 -m pytest -q` (tutta la suite) e
   riporta: quanti verdi/rossi/saltati, e quali sono i rossi. Se quel test è rosso, dillo: il brief lo
   dichiarava preesistente, ma va confermato che **non** sia una regressione di questo lavoro
   (confronta con `git stash`-equivalente: usa `.scratch/tema-prima/prima/*.py`).

## Regole

- **Non modificare il codice di produzione.** Se trovi un bug, lo scrivi nel report con file:riga e la
  correzione proposta; le modifiche le fa un altro giro.
- Puoi scrivere script di verifica in `.scratch/tema-prima/reviewA/`.
- Niente `git commit`, niente deploy.
- Non fidarti delle affermazioni del report: ogni numero che riporti deve venire da un comando che hai
  eseguito tu, e nel report scrivi **il comando**.

## Cosa riportare

Per ogni punto 1-9: verdetto (CONFERMATO / SMENTITO / NON VERIFICABILE), il numero misurato, il
comando, e se l'accettazione del ticket era scritta in modo ambiguo. In fondo: l'elenco delle
affermazioni del report che **non** hai potuto verificare e perché, e i 3 problemi più gravi in ordine
di gravità per il prodotto.

---

**Correzione (ticket 11, D10):** `ASSI_CANONE_PATH` e `KW_TFIDF_DIR` — non le `YACA_ASSI_CANONE_PATH` / `YACA_KW_TFIDF_DIR` che stavano qui sopra. Il codice legge le prime due: le `YACA_*` erano no-op silenziosi, e chi cambiava artefatti alternativi credeva di averlo fatto.
