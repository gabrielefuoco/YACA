Status: open
Type: task
Blocked by: 01

# 02 — Via le cinque modalità (e il flag che le cabla)

## Perché

Con `MODI_ABILITATI=1` (in produzione, `docker-compose.yml:44`) le modalità sono cablate in
`src/profile/modo.js` (`leggiModoAttivo`, `profiloDelModo`, `opzioniGrafoDi`, `conformeAlModo`),
in `src/profile/attivazioneModi.js`, in `src/cache/shelfKey.js` (`modoPerChiave`) e nel pool
(leve della modalità). Con il profilo-persona il tipo è un campo del profilo: il flag e il suo
cablaggio non servono più.

## Cosa deve uscire

- Rimozione del flag `MODI_ABILITATI` e di tutto il cablaggio che lo legge.
- Le leve vengono dal **tipo del profilo** (ticket 03), non da un flag d'ambiente.
- `chiaveCacheScaffali` (`src/cache/shelfKey.js`) senza il suffisso `::modo`: la chiave è il
  profilo.
- I test che difendono le cinque modalità **si cancellano o si riscrivono** (non sono una
  regressione: difendono il rimosso). Elenco da cercare con `grep -rn MODI_ABILITATI src tests`.

## Cosa NON deve uscire

- Modifiche al motore o al banco casi.
- Un nuovo flag che sostituisce il vecchio: il tipo di profilo è un dato, non un interruttore.

## Come si verifica

`grep -rn "MODI_ABILITATI" src tests` vuoto (resta solo lo storico in `.scratch/` e `docs/`);
`npm test` verde; la home automatica di un profilo `generale` identica a prima del refactor a
parità di semi.
