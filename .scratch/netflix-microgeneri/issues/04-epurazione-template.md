# 04 — Epurazione dei profili-template (`profileTemplates`)

Status: resolved
Type: task

## Il sospetto era giusto

`profileTemplates` era una catena morta: un array di ~10 KB in `src/catalog/presets.js` con 11 template di profilo («Generale», «Otaku Hardcore», «Serata di Coppia»…), servito dall'API, consumato da un hook, passato a una pagina e fermato in una prop che nessun componente leggeva.

Prove raccolte prima di toccare:

```
src/catalog/presets.js          definizione + controllo di validità all'avvio
src/api/configurazione.js       inviato in GET /api/configurazione/preset
index.js                        inviato in GET /api/presets
frontend/src/hooks/usePresets   setProfileTemplates(...) e ritorno
frontend/src/app/page.tsx       destructuring + handleTemplateApplied (48 righe)
frontend/src/components/pages/DashboardPage.tsx
                                onTemplateApplied dichiarata, mai usata
```

Nessun componente renderizzava un template. Nessun test lo citava.

## Cosa è stato rimosso

| file | righe | cosa |
|---|---|---|
| `src/catalog/presets.js` | ~230 | l'array, il loop di validazione all'avvio, l'export |
| `src/api/configurazione.js` | 2 | import e campo della risposta |
| `index.js` | 2 | import e campo della risposta |
| `frontend/src/hooks/usePresets.ts` | 4 | stato, setter, ritorno |
| `frontend/src/app/page.tsx` | ~50 | destructuring, `handleTemplateApplied`, la prop |
| `frontend/src/components/pages/DashboardPage.tsx` | 1 | il tipo della prop |
| `frontend/src/types/index.ts` | 8 | l'interfaccia `ProfileTemplate` |

Verifica: `tsc --noEmit` pulito, backend che carica, `getPresets()` invariato.

## Perché non è rimasto un test

La catena non aveva comportamento: rimuoverla non può regredire. Il rischio era l'opposto, cioè lasciarla lì a suggerire che l'attivazione dei cataloghi passi dai template — che è esattamente l'equivoco in cui siamo caduti noi. I cataloghi nuovi vanno in Esplora, spenti.
