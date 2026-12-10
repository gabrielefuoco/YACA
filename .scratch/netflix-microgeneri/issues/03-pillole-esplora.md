# 03 — Pillole di Esplora per le categorie nuove

Status: resolved
Type: task

## Cosa è stato fatto

`frontend/src/components/dashboard/ExplorePanel.tsx`:

1. `ESPLORA_CATEGORIES` passa da 12 a 19 voci. Nuove: `🎄 Natale & Halloween`, `🕰️ Classici Eterni`, `📚 Tratti da Libri`, `🌍 Cinema dal Mondo`, `💕 Romantico`, `🏳️‍🌈 LGBTQ+`, `🙏 Fede & Spiritualità`. L'ordine è quello dei raggruppamenti: identità e mondo salgono dopo «Cinema d'Autore», le nicchie stagionali restano in alto.
2. `cleanCategory()` ora normalizza **case e spazi** oltre ai caratteri invisibili. Prima il confronto era `===` su stringhe scritte a mano in due file diversi: un `🌍 Cinema dal mondo` contro `🌍 Cinema dal Mondo` faceva sparire la pillola senza un errore da nessuna parte. L'emoji resta significativa (due categorie iniziano con 🔥).

## Perché non basta la `category` da sola

Il backend (`src/profile/cataloghiEsplora.js`) restituisce `gruppi.tutti` come lista piatta: le categorie sono **solo** un fatto di frontend. Un catalogo con una categoria fuori da `ESPLORA_CATEGORIES` non è rotto, ma è invisibile fuori da «Tutti». È il modo più silenzioso di perdere un catalogo: per questo `data/audit.js` confronta le `category` dei preset con l'array delle pillole e segnala le differenze.

## Nota su `🏮 Solo Anime`

Non è una pillola: gli anime vengono divisi in «Film anime» e «Serie anime» in base al `media`, con l'iniezione dopo «🔥 Top & Trend». L'audit ignora quella categoria di proposito.
