# Security Audit: IDOR su `POST /api/configure` e rotte sorelle

## 1. Verdict

**REAL** su due rotte legacy montate in [`index.js`](index.js), **NOT REAL** sulle rotte moderne/di dominio e sulla rotta Stremio di aggiornamento collezione:

| Rotta | Verdetto | Sfruttabilità | Stato (viva / morta) | Evidenza chiave |
|---|---|---|---|---|
| `POST /api/configure` (`index.js:240`) | **REAL** | **Unauthenticated IDOR** (lettura + scrittura + modifica Stremio) | **MORTA** | `src/api/configure/validators.js:38-40` accetta `req.body?.userId \|\| req.query?.userId` se la sessione JWT manca o è invalida; `src/api/configure/index.js:169` restituisce `apiKeys` |
| `POST /api/auth/trakt/disconnect` (`index.js:168`) | **REAL** | **Unauthenticated IDOR** (cancellazione token Trakt altrui) | **MORTA** | `src/api/auth/index.js:237-248` parte da `let userId = req.body?.userId;` e in caso di cookie assente/invalido usa `req.body.userId` |
| `POST /api/configurazione` (`index.js:179`, `src/api/configurazione.js:27`) | **NOT REAL** | Protetta | **VIVA** | `router.use(richiedeSessione)` (`src/api/configurazione.js:6`) + `req.user = { userId: req.utenteId }` (`src/api/configurazione.js:30`) |
| `DELETE /api/auth/trakt` (`index.js:169`) | **NOT REAL** (ma handler da blindare) | Protetta dal middleware | **VIVA** | `richiedeSessione` verifica `yaca_session` prima di `traktDisconnectHandler` |
| `/api/stremio-addon-update` (reale: `POST /stremio-addon-update` in `src/api/stremio.js:92`) | **NOT REAL** (nessun IDOR su DB YACA) | Richiede `authKey` Stremio del bersaglio; nessun read/write su DB YACA | **MORTA** (`/api/stremio-addon-update` non esiste; `/stremio-addon-update` non ha chiamanti) | `src/api/stremio.js:92-117` usa solo `authKey` + `manifestUrl` dal body verso Stremio API |

Nota su `src/api/middleware/inputSanitizer.js`: il precedente audit citava `inputSanitizer.js`, ma `inputSanitizer` non è neppure montato su `POST /api/configure` o `POST /api/auth/trakt/disconnect` (è montato solo su `GET /api/user/:userId` a `index.js:190`), e si limita a verificare `typeof userIdInput !== 'string'` e operatori `$` (`src/api/middleware/inputSanitizer.js:7-34`) — non fa alcuna verifica di autenticazione o ownership.

---

## 2. Analisi dettagliata ed Evidence Quotes

### 2.1 Modello di autenticazione (`src/api/middleware/sessione.js`)

Il sistema usa il cookie HttpOnly `yaca_session` contenente un JWT firmato con `getJwtSecret()` (`src/api/auth/index.js:54-71, 138-139`). L'helper unico di verifica è `utenteDallaSessione(req)` (`src/api/middleware/sessione.js:26-37`):

```js
// src/api/middleware/sessione.js:26-37
function utenteDallaSessione(req) {
    const token = req.cookies && req.cookies[COOKIE];
    if (!token) return null;
    try {
        const jwt = require('jsonwebtoken');
        const { getJwtSecret } = require('../auth/index');
        const decoded = jwt.verify(token, getJwtSecret());
        return decoded && decoded.userId ? decoded.userId : null;
    } catch (e) {
        return null;
    }
}
```

Il middleware `richiedeSessione` (`src/api/middleware/sessione.js:40-52`) rifiuta con `401` (`{ error: { code: 'non_autenticato', message: 'Sessione assente o scaduta.' } }`) se `utenteDallaSessione(req)` è falsy e valorizza `req.utenteId = userId`. Le rotte di dominio moderne (`src/api/profilo.js:6`, `src/api/configurazione.js:6`, `src/api/ricerca.js:7`) applicano `router.use(richiedeSessione)` e ricavano l'utente esclusivamente da `req.utenteId`.

### 2.2 `POST /api/configure` (`index.js:240`, `src/api/configure/*`)

In `index.js`:

```js
// index.js:238-240
// 2. Registra endpoint configuration (Frontend Web)
const configureLimiter = rateLimit({ windowMs: 60 * 1000, limit: 30, standardHeaders: true, legacyHeaders: false });
app.post('/api/configure', cookieParser(), configureLimiter, configureRoute);
```

Non è montato `richiedeSessione` (né `inputSanitizer`). `configureRoute` (`src/api/configure/index.js:51-57`) chiama `validateAuth(req)` (`src/api/configure/validators.js:27-45`):

```js
// src/api/configure/validators.js:27-45
function validateAuth(req) {
    const token = req.cookies?.yaca_session;
    if (token) {
        try {
            const { getJwtSecret } = require('../auth/index');
            req.user = jwt.verify(token, getJwtSecret());
        } catch (err) {
            // Invalid token
        }
    }

    if (!req.user?.userId && (req.body?.userId || req.query?.userId)) {
        req.user = { userId: req.body?.userId || req.query?.userId };
    }

    if (!req.user?.userId) {
        throw { status: 401, message: 'Non autenticato. Effettua il login.' };
    }
}
```

**Cosa succede quando la sessione è assente o invalida:**
1. `req.user?.userId` resta `undefined`, quindi le righe `38-40` popolano `req.user = { userId: req.body?.userId || req.query?.userId }`.
2. **Scrittura arbitraria su account altrui:** `configureRoute` (`src/api/configure/index.js:54-147`) passa `userId` a `UserConfig.resolveUserConfig(userId)` e `UserConfig.saveUser(updateData)` (`src/models/UserConfig.js:58, 236`), sovrascrivendo `profiles`, `customCatalogs`, `config.activeProfileId`, `config.configVersion`, `email` e `apiKeys` della vittima, e scatenando persino `updateStremioAddonCollection(userDoc.apiKeys.stremio, manifestUrl)` (`src/api/configure/index.js:157-162`) con la chiave Stremio della vittima.
3. **Lettura di ritorno (`read-back`):** la risposta JSON di `POST /api/configure` (`src/api/configure/index.js:164-175`) espone direttamente `apiKeys: userDoc.apiKeys`:
   ```js
   // src/api/configure/index.js:169
   apiKeys: userDoc.apiKeys, // Return keys for frontend state sync
   ```
   Poiché `UserConfig._mergeView` (`src/models/UserConfig.js:396`) include `stremio`, `tmdb`, `trakt`, `traktRefreshToken` e `traktExpiresAt` e `validateKeys` (`src/api/configure/validators.js:59-64`) preserva i token esistenti quando omessi nel body, un attaccante senza cookie può leggere i token `stremio`/`tmdb`/`trakt` della vittima.
4. **Comportamento con `addonUuid`:** `saveUser` non legge `req.body.addonUuid` (usa `targetUserId` come `userId` su `UserAccount.findOne({ userId: targetUserId })`). Tuttavia, passando un `addonUuid` nel campo `req.body.userId`, `UserConfig.resolveUserConfig(handle)` (`src/models/UserConfig.js:320-328`) risolve comunque l'account della vittima tramite `addonUuid` in `existingUser`: `validateKeys` copia `trakt`/`traktRefreshToken`/`traktExpiresAt` dalla vittima nel nuovo `UserAccount` creato con `userId = <addonUuid>` e li restituisce nella risposta (`userDoc.apiKeys`).

**Exploitability:** **Unauthenticated IDOR** (non richiede cookie né sessione; funziona passando `userId` in `body` o `query`).

### 2.3 `POST /api/auth/trakt/disconnect` (`index.js:168`, `src/api/auth/index.js:236-267`)

```js
// index.js:168-169
app.post('/api/auth/trakt/disconnect', cookieParser(), traktDisconnectHandler);
app.delete('/api/auth/trakt', cookieParser(), richiedeSessione, traktDisconnectHandler);
```

```js
// src/api/auth/index.js:236-254
async function traktDisconnectHandler(req, res) {
    let userId = req.body?.userId;
    const token = req.cookies?.[COOKIE_NAME];

    if (token) {
        try {
            const decoded = jwt.verify(token, getJwtSecret());
            if (decoded?.userId) {
                userId = decoded.userId;
            }
        } catch (err) {
            // Se il cookie non è valido, usa req.body.userId se fornito
        }
    }

    if (!userId) {
        return res.status(401).json({ success: false, error: 'Non autorizzato o userId mancante.' });
    }
```

**Exploitability:** **Unauthenticated IDOR**. Chiunque senza cookie (o con cookie invalido) può inviare `POST /api/auth/trakt/disconnect` con `{ "userId": "<vittima>" }` ed eseguire `disconnettiTrakt(userId)` (`src/configurazione/door.js:307-316`), cancellando `apiKeys.trakt`, `apiKeys.traktRefreshToken` e `apiKeys.traktExpiresAt` della vittima. (`DELETE /api/auth/trakt` è protetta da `richiedeSessione`, ma l'handler stesso conserva la logica insicura.)

### 2.4 Confronto con `POST /api/configurazione` e rotte profilo (`src/api/configurazione.js`, `src/api/profilo.js`)

- `index.js:178-179`: `cookieParser()` è montato prima di `profiloRoutes` e `configurazioneRoutes`.
- `src/api/configurazione.js:6`: `router.use(richiedeSessione);`
- `src/api/configurazione.js:27-31`:
  ```js
  router.post('/', async (req, res) => {
      try {
          // Forza l'utente autenticato nella sessione: il client non può passare userId
          req.user = { userId: req.utenteId };
          return await configureRoute(req, res);
  ```
  Poiché `richiedeSessione` garantisce un cookie `yaca_session` valido e `req.user` è sovrascritto con `req.utenteId` (derivato da `utenteDallaSessione(req)`), `validateAuth(req)` non entra mai nel ramo di fallback su `req.body?.userId || req.query?.userId`.
- `src/api/profilo.js:6`: `router.use(richiedeSessione);` e ogni handler legge solo `req.utenteId`.
- Helper esistente: `utenteDallaSessione(req)` e `richiedeSessione` in `src/api/middleware/sessione.js`.

### 2.5 Confronto con `/api/stremio-addon-update` (`src/api/stremio.js:92-117`)

- La rotta `/api/stremio-addon-update` non esiste: `stremioRoutes` è montato su `'/'` (`index.js:112`), quindi la rotta legacy è `POST /stremio-addon-update` (`src/api/stremio.js:92`).
- Non legge `userId` né `addonUuid` e non scrive né legge configurazioni utente dal DB YACA in risposta HTTP: richiede `{ authKey, manifestUrl }` (con `manifestUrl` validato su `HOST_URL` da `validateManifestUrl`, `src/stremio/collection.js:44-59`) e invoca `updateStremioAddonCollection(authKey, manifestUrl)`. Non è un IDOR sul DB YACA (anche se espone un relay non autenticato verso Stremio API per chi possiede già una `authKey`, ed è codice morto lato frontend).

---

## 3. Verifica dead code (`rg` + flusso Stremio)

Ricerca eseguita su `frontend/src`, `src/**`, `scripts/**`, `ops/**`:
- `POST /api/configure`: **0 chiamanti**. `frontend/src/lib/api.ts:129-132` chiama `POST /api/configurazione` (rimuovendo `userId` dal body). Nel flusso Stremio: `src/stremio/manifest.js:269` imposta `configurationURL: "${hostUrl}/${configHandle}/configure"`, `src/api/stremio.js:346-361` fa redirect `302` da `GET /:userHandle/configure` a `FRONTEND_URL` o `/`, e `frontend/src/app/page.tsx` usa `api.authMe()`, `api.getProfile()` e `api.configure(...)` (`POST /api/configurazione`). (`src/api/configure/index.js` resta invece **vivo** perché importato da `src/api/configurazione.js:9`).
- `POST /api/auth/trakt/disconnect`: **0 chiamanti**. `frontend/src/lib/api.ts:119-120` usa `DELETE /api/auth/trakt`.
- `POST /stremio-addon-update` / `/api/stremio-addon-update`: **0 chiamanti**. `frontend/src/lib/api.ts:133-134` instrada `stremioAddonUpdate` su `POST /api/configurazione` e `tests/clientDomainGuard.test.js:17` vieta `/api/stremio-addon-update` in `frontend/src`.

---

## 4. Chosen Fix

1. **Rimozione delle rotte legacy morte in `index.js` (approccio (a)):**
   - Rimuovere `app.post('/api/configure', ...)` (`index.js:238-240`), `configureLimiter` e l'import `configureRoute` (`index.js:13`).
   - Rimuovere `app.post('/api/auth/trakt/disconnect', ...)` (`index.js:168`).
2. **Hardening defense-in-depth degli handler condivisi (approccio (b)):**
   - In `src/api/configure/validators.js` (`validateAuth`): sostituire la verifica JWT inline e il fallback `req.body?.userId || req.query?.userId` con `utenteDallaSessione(req)` (più eventuale `req.utenteId` già validato da `richiedeSessione`), rifiutando con `401` se assente.
   - In `src/api/auth/index.js` (`traktDisconnectHandler`): rimuovere completamente `req.body?.userId` e risolvere `userId` solo da `req.utenteId || utenteDallaSessione(req)`.
3. **Aggiornamento / aggiunta test Jest:**
   - Aggiornare `tests/traktDisconnect.test.js` (che testava il vecchio fallback insicuro su `req.body.userId` senza cookie).
   - Aggiungere `tests/configureIdorSecurity.test.js` che dimostra la chiusura dell'IDOR sia su `configureRoute`/`/api/configurazione` sia su `traktDisconnectHandler` e l'assenza delle rotte morte in `index.js`.

---

## 5. Patch (Unified Diff — applicabile con `git apply`)

```diff
diff --git a/index.js b/index.js
index 7a1d23b..f4b0c91 100644
--- a/index.js
+++ b/index.js
@@ -10,7 +10,6 @@ const path = require('path');
 const fs = require('fs');
 const rateLimit = require('express-rate-limit');
 
-const configureRoute = require('./src/api/configure/index');
 const UserConfig = require('./src/models/UserConfig');
 const { getPresets, profileTemplates } = require('./src/catalog/presets');
 const { getCatalogKind } = require('./src/catalog/catalogKind');
@@ -165,7 +164,6 @@ app.post('/api/auth/login', cookieParser(), authLimiter, loginHandler);
 app.get('/api/auth/me', cookieParser(), meHandler);
 app.post('/api/auth/logout', cookieParser(), logoutHandler);
 app.post('/api/auth/stremio', cookieParser(), stremioAuthHandler);
-app.post('/api/auth/trakt/disconnect', cookieParser(), traktDisconnectHandler);
 app.delete('/api/auth/trakt', cookieParser(), richiedeSessione, traktDisconnectHandler);
 app.get('/api/auth/trakt', cookieParser(), richiedeSessione, traktHealthHandler);
 app.post('/api/auth/trakt/code', cookieParser(), richiedeSessione, traktCodeHandler);
@@ -235,11 +233,6 @@ app.post('/api/clear-cache', cookieParser(), async (req, res) => {
 
 
 
-// 2. Registra endpoint configuration (Frontend Web)
-const configureLimiter = rateLimit({ windowMs: 60 * 1000, limit: 30, standardHeaders: true, legacyHeaders: false });
-app.post('/api/configure', cookieParser(), configureLimiter, configureRoute);
-
-
 // Catch-all route per gestire il routing lato client di Next.js (Solo per richieste che sembrano pagine).
 // Se il volume frontend/out è vuoto o assente (ticket 56), l'addon non deve cadere né sollevare eccezioni:
 const frontendIndexPath = path.join(__dirname, 'frontend', 'out', 'index.html');
diff --git a/src/api/auth/index.js b/src/api/auth/index.js
index 8e4b52e..d9a21f4 100644
--- a/src/api/auth/index.js
+++ b/src/api/auth/index.js
@@ -229,27 +229,16 @@ async function logoutHandler(req, res) {
 }
 
 /**
- * POST /api/auth/trakt/disconnect
- * Body: { userId? }
+ * DELETE /api/auth/trakt
  * Removes Trakt tokens (trakt, traktRefreshToken, traktExpiresAt) from UserAccount.
+ * Resolves userId exclusively from the verified session.
  */
 async function traktDisconnectHandler(req, res) {
-    let userId = req.body?.userId;
-    const token = req.cookies?.[COOKIE_NAME];
-
-    if (token) {
-        try {
-            const decoded = jwt.verify(token, getJwtSecret());
-            if (decoded?.userId) {
-                userId = decoded.userId;
-            }
-        } catch (err) {
-            // Se il cookie non è valido, usa req.body.userId se fornito
-        }
-    }
+    const { utenteDallaSessione } = require('../middleware/sessione');
+    const userId = req.utenteId || utenteDallaSessione(req);
 
     if (!userId) {
-        return res.status(401).json({ success: false, error: 'Non autorizzato o userId mancante.' });
+        return res.status(401).json({ success: false, error: 'Non autorizzato.' });
     }
 
     try {
diff --git a/src/api/configure/validators.js b/src/api/configure/validators.js
index 3c7a12b..8d5e4a1 100644
--- a/src/api/configure/validators.js
+++ b/src/api/configure/validators.js
@@ -22,23 +22,16 @@ function normalizeInputString(value) {
     return value.trim();
 }
 
-const jwt = require('jsonwebtoken');
+const { utenteDallaSessione } = require('../middleware/sessione');
 
 function validateAuth(req) {
-    const token = req.cookies?.yaca_session;
-    if (token) {
-        try {
-            const { getJwtSecret } = require('../auth/index');
-            req.user = jwt.verify(token, getJwtSecret());
-        } catch (err) {
-            // Invalid token
-        }
+    const sessionUserId = utenteDallaSessione(req);
+    if (sessionUserId) {
+        req.user = { userId: sessionUserId };
+    } else if (!req.user?.userId && req.utenteId) {
+        req.user = { userId: req.utenteId };
     }
 
-    if (!req.user?.userId && (req.body?.userId || req.query?.userId)) {
-        req.user = { userId: req.body?.userId || req.query?.userId };
-    }
-
     if (!req.user?.userId) {
         throw { status: 401, message: 'Non autenticato. Effettua il login.' };
     }
diff --git a/tests/traktDisconnect.test.js b/tests/traktDisconnect.test.js
index 9f2c11d..b3a8402 100644
--- a/tests/traktDisconnect.test.js
+++ b/tests/traktDisconnect.test.js
@@ -16,9 +16,12 @@ jest.mock('../src/models/UserAccount', () => ({
     findOneAndUpdate: jest.fn()
 }));
 
-const { traktDisconnectHandler } = require('../src/api/auth/index.js');
+const jwt = require('jsonwebtoken');
+const { traktDisconnectHandler, getJwtSecret } = require('../src/api/auth/index.js');
 const { syncTraktTokensToDb, refreshTraktTokens, traktClient } = require('../src/clients/trakt');
 const UserAccount = require('../src/models/UserAccount');
 
+const signSessionCookie = (userId) => jwt.sign({ userId }, getJwtSecret());
+
 describe('Trakt Disconnect & traktExpiresAt Persistence', () => {
     beforeEach(() => {
@@ -28,24 +31,26 @@ describe('Trakt Disconnect & traktExpiresAt Persistence', () => {
     });
 
     describe('traktDisconnectHandler', () => {
-        it('should return 401 if no userId and no cookie are provided', async () => {
-            const req = { body: {}, cookies: {} };
+        it('should return 401 if no session cookie is provided even with body.userId', async () => {
+            const req = { body: { userId: 'victim-user' }, cookies: {} };
             const res = {
                 status: jest.fn().mockReturnThis(),
                 json: jest.fn()
             };
 
             await traktDisconnectHandler(req, res);
 
             expect(res.status).toHaveBeenCalledWith(401);
+            expect(UserAccount.findOneAndUpdate).not.toHaveBeenCalled();
             expect(res.json).toHaveBeenCalledWith(expect.objectContaining({
                 success: false,
-                error: expect.stringContaining('userId mancante')
+                error: 'Non autorizzato.'
             }));
         });
 
-        it('should unset apiKeys.trakt, traktRefreshToken, and traktExpiresAt from UserAccount', async () => {
-            const req = { body: { userId: 'user-to-disconnect' }, cookies: {} };
+        it('should unset apiKeys.trakt, traktRefreshToken, and traktExpiresAt only for session user', async () => {
+            const token = signSessionCookie('user-to-disconnect');
+            const req = { body: { userId: 'foreign-victim-id' }, cookies: { yaca_session: token } };
             const res = {
                 status: jest.fn().mockReturnThis(),
                 json: jest.fn()
@@ -77,7 +82,8 @@ describe('Trakt Disconnect & traktExpiresAt Persistence', () => {
         });
 
         it('should return 404 if user not found in UserAccount', async () => {
-            const req = { body: { userId: 'unknown-user' }, cookies: {} };
+            const token = signSessionCookie('unknown-user');
+            const req = { body: {}, cookies: { yaca_session: token } };
             const res = {
                 status: jest.fn().mockReturnThis(),
                 json: jest.fn()
```

---

## 6. Jest Security Regression Test (`tests/configureIdorSecurity.test.js`)

```js
const fs = require('fs');
const path = require('path');
const http = require('http');
const express = require('express');
const cookieParser = require('cookie-parser');
const jwt = require('jsonwebtoken');

process.env.JWT_SECRET = process.env.JWT_SECRET || 'sec-test-configure-idor';
process.env.TMDB_API_KEY = process.env.TMDB_API_KEY || 'test-tmdb-key';

jest.mock('../src/models/UserConfig', () => ({
    resolveUserConfig: jest.fn(),
    saveUser: jest.fn()
}));

jest.mock('../src/models/UserAccount', () => ({
    findOneAndUpdate: jest.fn()
}));

jest.mock('../src/api/configure/profileProcessor', () => ({
    processProfiles: jest.fn().mockResolvedValue([]),
    createGlobalProfileInput: jest.fn(() => ({ id: 'global' }))
}));

jest.mock('../src/stremio', () => ({
    ...jest.requireActual('../src/stremio'),
    updateStremioAddonCollection: jest.fn().mockResolvedValue({ success: true })
}));

const UserConfig = require('../src/models/UserConfig');
const UserAccount = require('../src/models/UserAccount');
const configureRoute = require('../src/api/configure/index');
const configurazioneRouter = require('../src/api/configurazione');
const { traktDisconnectHandler, getJwtSecret } = require('../src/api/auth/index');
const { richiedeSessione } = require('../src/api/middleware/sessione');

function makeSessionCookie(userId) {
    const token = jwt.sign({ userId }, getJwtSecret());
    return `yaca_session=${token}`;
}

function sendJson(port, method, urlPath, body, cookie = null) {
    return new Promise((resolve, reject) => {
        const payload = body ? JSON.stringify(body) : null;
        const req = http.request({
            host: '127.0.0.1',
            port,
            path: urlPath,
            method,
            headers: {
                ...(payload ? { 'Content-Type': 'application/json', 'Content-Length': Buffer.byteLength(payload) } : {}),
                ...(cookie ? { Cookie: cookie } : {})
            }
        }, (res) => {
            let raw = '';
            res.on('data', (chunk) => { raw += chunk; });
            res.on('end', () => {
                let parsed = raw;
                try { parsed = JSON.parse(raw); } catch (_e) {}
                resolve({ status: res.statusCode, body: parsed });
            });
        });
        req.on('error', reject);
        if (payload) req.write(payload);
        req.end();
    });
}

describe('IDOR remediation: configure & trakt disconnect', () => {
    let server;
    let port;

    beforeAll(async () => {
        const app = express();
        app.use(express.json());
        app.use(cookieParser());
        app.use('/api/configurazione', configurazioneRouter);
        app.delete('/api/auth/trakt', richiedeSessione, traktDisconnectHandler);

        server = http.createServer(app);
        await new Promise((resolve) => server.listen(0, '127.0.0.1', resolve));
        port = server.address().port;
    });

    afterAll(async () => {
        await new Promise((resolve) => server.close(resolve));
    });

    beforeEach(() => {
        jest.clearAllMocks();
        UserConfig.resolveUserConfig.mockResolvedValue({
            userId: 'attacker-user',
            configVersion: 'v1',
            profiles: [{ id: 'global', name: 'Generale' }],
            apiKeys: {}
        });
        UserConfig.saveUser.mockResolvedValue({
            userId: 'attacker-user',
            apiKeys: {},
            config: { activeProfileId: 'global', configVersion: 'v2' }
        });
        UserAccount.findOneAndUpdate.mockResolvedValue({ userId: 'attacker-user', apiKeys: {} });
    });

    test('legacy unauthenticated routes /api/configure and /api/auth/trakt/disconnect are removed from index.js', () => {
        const indexSource = fs.readFileSync(path.join(__dirname, '..', 'index.js'), 'utf8');
        expect(indexSource).not.toMatch(/app\.post\(\s*['"]\/api\/configure['"]/);
        expect(indexSource).not.toMatch(/app\.post\(\s*['"]\/api\/auth\/trakt\/disconnect['"]/);
    });

    test('configureRoute rejects unauthenticated caller even with victim userId in body or query', async () => {
        for (const req of [
            { body: { userId: 'victim-user', activeProfileId: 'global' }, query: {}, cookies: {}, protocol: 'http', get: () => 'localhost' },
            { body: {}, query: { userId: 'victim-user' }, cookies: {}, protocol: 'http', get: () => 'localhost' },
            { body: { userId: 'victim-user' }, query: {}, cookies: { yaca_session: 'forged.jwt.token' }, protocol: 'http', get: () => 'localhost' }
        ]) {
            const res = { status: jest.fn().mockReturnThis(), json: jest.fn() };
            await configureRoute(req, res);
            expect(res.status).toHaveBeenCalledWith(401);
        }

        expect(UserConfig.resolveUserConfig).not.toHaveBeenCalled();
        expect(UserConfig.saveUser).not.toHaveBeenCalled();
    });

    test('POST /api/configurazione rejects unauthenticated request with foreign userId in body', async () => {
        const res = await sendJson(port, 'POST', '/api/configurazione', {
            userId: 'victim-user',
            activeProfileId: 'global'
        });

        expect(res.status).toBe(401);
        expect(UserConfig.resolveUserConfig).not.toHaveBeenCalled();
        expect(UserConfig.saveUser).not.toHaveBeenCalled();
    });

    test('POST /api/configurazione ignores foreign userId in body and writes only session user', async () => {
        const res = await sendJson(
            port,
            'POST',
            '/api/configurazione',
            { userId: 'victim-user', activeProfileId: 'global' },
            makeSessionCookie('attacker-user')
        );

        expect(res.status).toBe(200);
        expect(UserConfig.resolveUserConfig).toHaveBeenCalledWith('attacker-user');
        expect(UserConfig.resolveUserConfig).not.toHaveBeenCalledWith('victim-user');
        expect(UserConfig.saveUser).toHaveBeenCalledWith(expect.objectContaining({
            userId: 'attacker-user'
        }));
        expect(UserConfig.saveUser).not.toHaveBeenCalledWith(expect.objectContaining({
            userId: 'victim-user'
        }));
    });

    test('DELETE /api/auth/trakt ignores foreign userId in body and disconnects only session user', async () => {
        const res = await sendJson(
            port,
            'DELETE',
            '/api/auth/trakt',
            { userId: 'victim-user' },
            makeSessionCookie('attacker-user')
        );

        expect(res.status).toBe(200);
        expect(UserAccount.findOneAndUpdate).toHaveBeenCalledWith(
            { userId: 'attacker-user' },
            expect.any(Object),
            expect.any(Object)
        );
        expect(UserAccount.findOneAndUpdate).not.toHaveBeenCalledWith(
            { userId: 'victim-user' },
            expect.any(Object),
            expect.any(Object)
        );
    });
});
```
