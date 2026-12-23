Status: resolved
Type: grilling
Blocked by: —

# 01 — Il profilo torna persona: che forma ha il modello?

## Question

Il grilling del 23/12 ha chiuso la direzione: **più profili per account**, ognuno di tipo
`generale | anime | bambini`; `film` e `serie` non sono più caselle; nessuna migrazione (il db si
pulisce); per l'API il profilo è una scatola chiusa. Manca la **forma** del modello, e ogni altro
ticket la eredita.

Da chiudere:

1. **Dove vive il tipo** — campo esplicito `tipo: 'generale' | 'anime' | 'bambini'` sul profilo,
   immutabile dopo la creazione (come `modo` oggi, `applicaImmutabilitaModo`), con le leve
   tecniche *uscite* di `derivaLeve(tipo)` e non scrivibili? O derivato da `typeSelectors` +
   `kidsMode`?
2. **Che fine fa `modo`** — `src/profile/modo.js` (le cinque modalità, `MODI_ABILITATI`,
   `src/profile/attivazioneModi.js`) sparisce del tutto, o qualcosa si riusa? Chi legge ancora
   `leggiModoAttivo` / `profiloDelModo`?
3. **Gli id dei profili** — `nanoid`? `global` come id del primo? Chi crea il primo profilo di un
   account nuovo: alla registrazione, o pigramente alla prima lettura?
4. **La storia di visione è del profilo o dell'account?** Oggi con `MODI_ABILITATI=1`
   `contestoCronologia` collassa su `'global'` (una copia sola: `ProfileBuilder.syncStremioData`).
   Con profili-persone la storia torna per profilo? E Bambini, che deve isolare i semi, come
   ottiene una storia «sua»? (`TasteProfile` è per `(owner, context)`.)
5. **Cursori e cataloghi attivi** — per account o per profilo? (Con le modalità i cursori erano
   saliti all'account e i cataloghi attivi erano per modo.)
6. **Un addon o uno per profilo?** L'URL del manifest è `/:userHandle/…` (uno per account,
   `addonUuid`) e il profilo è quello attivo (`src/api/stremio.js:132`). Con più profili-persone:
   si resta su **un solo addon e il profilo attivo decide** cosa Stremio serve, oppure si va a
   **un URL per profilo**? La risposta decide anche come si vede in Stremio la home curata di un
   profilo che non è quello attivo.
7. **Il profilo attivo** — `risolviProfiloAttivo` (`src/profile/door.js`): regola
   `requested → activeProfileId → primo → 'global'`; chi lo cambia (solo l'app/dashboard, Stremio
   non ha un modo per farlo).

La decisione va scritta qui, con la forma risultante di `AddonConfig` (campi aggiunti, rimossi,
spostati) e cosa contiene un profilo nuovo.

## Vincoli già decisi (non si riaprono)

- Tipi ammessi: solo `generale`, `anime`, `bambini`.
- Nessuna migrazione: si pulisce il db.
- Per l'API il profilo è una scatola chiusa: un `profileId` e nessuno sguardo dentro.

## Risoluzione

### 1. Cosa possiede un profilo: una persona intera

Del **profilo**: storia di visione (i semi), watchlist, cursori (Tonalità, Notorietà), cataloghi
attivi e loro ordine, cura e istantanea.
Dell'**account**: credenziali (Stremio, Trakt, TMDB), lingua, regione, `includeAdult`,
`erdbConfig`, `addonUuid`, `config.activeProfileId`.
Il DNA era già stato ritirato (09/11/2026, ticket 12 di `profili-e-identita`): non torna.

### 2. Il tipo: esplicito, derivato in uscita, modificabile

`tipo: 'generale' | 'anime' | 'bambini'` sul profilo. Le leve sono uscite di `derivaLeve(tipo)`
(ticket 03) e non si scrivono a mano. `kidsMode` e `typeSelectors` spariscono: derivati.

Il tipo **si può cambiare** dopo la creazione. Cambiarlo **butta l'istantanea viva** — quelle
righe erano nate con altre leve (retrieval, filtri) — mentre la cura resta: sono istruzioni, e la
prossima compilazione rifà la home. Una regola sola, nessun profilo a metà.

### 3. Forma di `AddonConfig`

```
profiles: [{
  id,             // nanoid, opaco
  nome,           // libero
  emoji,
  tipo,           // 'generale' | 'anime' | 'bambini'
  catalogs: [],   // cataloghi attivi + ordine (del profilo)
  sliders: { tonalita, notorieta },
  settings: { onlyIta }   // filtri d'uscita del profilo
}]
config: {
  activeProfileId,
  language, region, includeAdult, tmdbKey, erdbConfig,
  fastPresetRefresh
}
```

Rimosso: `modo` (sostituito da `tipo`), `kidsMode`, `typeSelectors`, il collasso su `'global'`.

**Un account nuovo nasce con un solo profilo**: nome «Generale», tipo `generale`, attivo. Gli
altri si creano (ticket 04). Gli id sono `nanoid` opachi: l'id speciale `global` sparisce.
Invarianti: almeno un profilo; l'ultimo non si elimina.

### 4. Il profilo attivo e Stremio

`config.activeProfileId`; risoluzione `requested (se appartiene all'account) → activeProfileId →
primo`. Lo cambia **solo l'app** (rotte con sessione o con token): Stremio non ha un modo per
farlo.

**Un addon solo per account**, l'URL non cambia (`/:userHandle/manifest.json`): è il profilo
attivo a decidere cosa Stremio serve. Resta la nota di ritardo: il client tiene il manifest in
cache e rilegge all'avvio — l'interfaccia deve dirlo, come già fa per le modalità.

### 5. Storia e sincronizzazione

La storia è **per profilo** (`context = profileId`): `WatchHistory` e `TasteProfile` per
`(owner, profilo)`; `contestoCronologia` torna al profilo (via il collasso su `'global'`).

La sincronizzazione Stremio scrive **a tutti i profili dell'account** (fan-out), che sono pochi
(uno alla partenza, tre nel caso tipico). Resta la guardia che `ProfileBuilder.syncStremioData`
racconta di aver già pagato: **un documento per (titolo, profilo)**, contatori con `$max`,
nessun gonfiaggio a ogni sync.

Trakt non è in questo progetto: resta com'è, non è un consumatore dell'API.

### 6. Tabula rasa

Nessuna migrazione (ticket 06).
