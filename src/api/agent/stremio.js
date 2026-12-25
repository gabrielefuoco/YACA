/**
 * src/api/agent/stremio.js
 *
 * Le rotte dell'account Stremio sotto `/api/agent/v1` (handoff v6 §1–§3):
 *  - addon: lettura sanificata, installa/aggiorna YACA, installa/aggiorna/abilita/riordina/
 *    rimuovi addon, salute, snapshot e ripristino;
 *  - libreria Stremio (Datastore `libraryItem`): elenco sanificato con diagnostica, correzione,
 *    rimozione con tombstone, riparazione, meta, snapshot e ripristino;
 *  - sotto-profili Stremio (Supporters, feature-detect): elenco, addon per profilo, collegamento
 *    con i profili YACA.
 *
 * **Perimetro dei segreti.** Nessuna rotta accetta né restituisce `authKey` o `transportUrl`:
 * la chiave si legge dall'account autenticato (`req.utenteId`), le mutazioni si fanno per id
 * (`manifest.id`) o chiave canonica, le risposte sono sempre sanificate.
 */
const { richiedeSessione, erroreDominio } = require('../middleware/sessione');
const { accountDi } = require('../../configurazione');
const api = require('../../stremio/accountApi');
const { ErroreStremio } = api;
const addon = require('../../stremio/gestioneAddon');
const libreria = require('../../stremio/libreriaStremio');
const profili = require('../../stremio/profiliStremio');

function protetta(handler) {
    return [richiedeSessione, esegui(handler)];
}

function esegui(handler) {
    return async (req, res) => {
        try {
            const esito = await handler(req, res);
            if (res.headersSent) return undefined;
            return res.json(esito);
        } catch (err) {
            if (err && err.name === 'ErroreStremio' && err.code) {
                return erroreDominio(res, err.status || 502, err.code, err.message, err.details || null);
            }
            if (err && (err.name === 'ProfiloNonValidoError' || err.name === 'ProfiloNonTrovatoError') && err.code) {
                return erroreDominio(res, err.status || 400, err.code, err.message);
            }
            console.error(`[AgentStremio] ${req.method} ${req.path} fallita:`, err?.message || err);
            return erroreDominio(res, 500, 'non_disponibile', 'Servizio non disponibile.');
        }
    };
}

async function chiaveStremio(userId) {
    const account = await accountDi(userId).catch(() => null);
    const authKey = account?.apiKeys?.stremio;
    if (!authKey) {
        throw new ErroreStremio(
            'stremio_non_collegato',
            "Nessuna chiave Stremio associata a questo account: collega Stremio prima di usare le rotte dell'account.",
            { status: 409 }
        );
    }
    return authKey;
}

function hostDaRichiesta(req) {
    return req.context?.hostUrl || `${req.protocol}://${req.get('host')}`;
}

function booleanoDaQuery(valore) {
    const v = String(valore ?? '').trim().toLowerCase();
    return v === '1' || v === 'true' || v === 'si' || v === 'yes';
}

function interoDaQuery(valore, defaultValue = null) {
    if (valore === undefined || valore === null || valore === '') return defaultValue;
    const n = Number(valore);
    return Number.isFinite(n) ? n : defaultValue;
}

function body(req) {
    return req.body && typeof req.body === 'object' ? req.body : {};
}

/**
 * Registra le rotte sul router dell'agente. `profiloDiAccount(userId, richiesto)` arriva
 * da `src/api/agent/index.js`: verifica la proprietà del profilo YACA richiesto.
 */
function registraRotteStremio(router, { profiloDiAccount }) {
    // --- §1 Addon ---------------------------------------------------------

    router.get('/stremio/addon', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        return addon.elencaAddon({ userId: req.utenteId, authKey });
    }));

    router.post('/stremio/addon/yaca/installa', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        return addon.installaOAggiornaYaca({ userId: req.utenteId, authKey, hostUrl: hostDaRichiesta(req) });
    }));

    router.post('/stremio/addon/yaca/aggiorna', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        return addon.installaOAggiornaYaca({ userId: req.utenteId, authKey, hostUrl: hostDaRichiesta(req) });
    }));

    router.post('/stremio/addon/installa', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        const corpo = body(req);
        const id = corpo.id !== undefined && corpo.id !== null ? String(corpo.id).trim() : '';
        const url = typeof corpo.url === 'string' ? corpo.url.trim() : '';
        const dryRun = corpo.dryRun === true;
        if (url) {
            return addon.installaAddonDaUrl({ userId: req.utenteId, authKey, url, dryRun });
        }
        if (!id || id === addon.ADDON_ID) {
            return addon.installaOAggiornaYaca({ userId: req.utenteId, authKey, hostUrl: hostDaRichiesta(req) });
        }
        throw new ErroreStremio('richiesta_non_valida', 'Indicare `url` del manifest oppure `id` di YACA.', { status: 400 });
    }));

    router.post('/stremio/addon/collezione-ripara', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        const corpo = body(req);
        return addon.riparaCollezioneVuota({ userId: req.utenteId, authKey, conferma: corpo.conferma === true || corpo.confirm === true });
    }));

    router.post('/stremio/addon/snapshot', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        return addon.creaSnapshotAddon({ userId: req.utenteId, authKey, causa: body(req).causa || 'manuale' });
    }));

    router.get('/stremio/addon/snapshot', ...protetta(async (req) => addon.elencaSnapshotAddon({
        userId: req.utenteId,
        limit: interoDaQuery(req.query?.limit, 20)
    })));

    router.post('/stremio/addon/snapshot/:id/ripristina', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        return addon.ripristinaSnapshotAddon({ userId: req.utenteId, authKey, snapshotId: req.params.id });
    }));

    router.get('/stremio/addon/salute', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        return addon.saluteAddon({ userId: req.utenteId, authKey });
    }));

    router.post('/stremio/addon/:id/aggiorna', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        return addon.aggiornaAddon({ userId: req.utenteId, authKey, id: req.params.id });
    }));

    router.patch('/stremio/addon/:id', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        const corpo = body(req);
        return addon.modificaAddon({
            userId: req.utenteId,
            authKey,
            id: req.params.id,
            abilitato: corpo.abilitato,
            ordine: corpo.ordine
        });
    }));

    router.delete('/stremio/addon/:id', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        const force = body(req).force === true || booleanoDaQuery(req.query?.force);
        return addon.rimuoviAddon({ userId: req.utenteId, authKey, id: req.params.id, force });
    }));

    // --- §2 Libreria Stremio (Datastore) ---------------------------------

    router.get('/stremio/libreria', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        const profilo = await profiloDiAccount(req.utenteId, req.query?.profileId);
        return libreria.elencaLibreria({
            userId: req.utenteId,
            authKey,
            profileId: profilo ? String(profilo.id) : null,
            soloSospetti: booleanoDaQuery(req.query?.soloSospetti),
            limit: interoDaQuery(req.query?.limit, 100),
            offset: interoDaQuery(req.query?.offset, 0)
        });
    }));

    router.get('/stremio/libreria/diagnostica', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        const profilo = await profiloDiAccount(req.utenteId, req.query?.profileId);
        return libreria.diagnosticaLibreria({
            userId: req.utenteId,
            authKey,
            profileId: profilo ? String(profilo.id) : null
        });
    }));

    router.get('/stremio/libreria/meta', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        return libreria.metaLibreria({ userId: req.utenteId, authKey });
    }));

    router.post('/stremio/libreria/snapshot', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        return libreria.creaSnapshotLibreria({ userId: req.utenteId, authKey, causa: body(req).causa || 'manuale' });
    }));

    router.get('/stremio/libreria/snapshot', ...protetta(async (req) => libreria.elencaSnapshotLibreria({
        userId: req.utenteId,
        limit: interoDaQuery(req.query?.limit, 20)
    })));

    router.post('/stremio/libreria/snapshot/:id/ripristina', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        return libreria.ripristinaSnapshotLibreria({ userId: req.utenteId, authKey, snapshotId: req.params.id });
    }));

    router.post('/stremio/libreria/ripara', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        const corpo = body(req);
        const dryRun = corpo.dryRun === undefined ? false : corpo.dryRun === true;
        return libreria.riparaLibreria({ userId: req.utenteId, authKey, dryRun });
    }));

    router.post('/stremio/libreria/:chiave/correggi', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        const corpo = body(req);
        const profilo = await profiloDiAccount(req.utenteId, corpo.profileId ?? req.query?.profileId);
        return libreria.correggiItem({
            userId: req.utenteId,
            authKey,
            chiave: req.params.chiave,
            medium: corpo.medium,
            tmdbId: corpo.tmdbId,
            profileId: profilo ? String(profilo.id) : null,
            motivo: corpo.motivo
        });
    }));

    router.delete('/stremio/libreria/:chiave', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        const corpo = body(req);
        const profilo = await profiloDiAccount(req.utenteId, corpo.profileId ?? req.query?.profileId);
        const dryRun = corpo.dryRun === true || booleanoDaQuery(req.query?.dryRun);
        return libreria.rimuoviItem({
            userId: req.utenteId,
            authKey,
            chiave: req.params.chiave,
            profileId: profilo ? String(profilo.id) : null,
            dryRun
        });
    }));

    // --- §4 Manifest: stato leggibile e refresh forzato (handoff v8) -------

    router.get('/stremio/manifest', ...protetta(async (req) => {
        const manifestStato = require('../../stremio/manifestStato');
        return manifestStato.statoManifest({ userId: req.utenteId, hostUrl: hostDaRichiesta(req) });
    }));

    router.post('/stremio/manifest/refresh', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        const manifestStato = require('../../stremio/manifestStato');
        return manifestStato.forzaRefreshManifest({ userId: req.utenteId, authKey, hostUrl: hostDaRichiesta(req) });
    }));

    // --- §3 Sotto-profili Stremio ----------------------------------------

    router.get('/stremio/profili', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        return profili.elencaProfili({ userId: req.utenteId, authKey });
    }));

    router.get('/stremio/profili/:id/addon', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        return profili.leggiAddonProfilo({ userId: req.utenteId, authKey, stremioProfiloId: req.params.id });
    }));

    router.put('/stremio/profili/:id/addon', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        const corpo = body(req);
        return profili.modificaAddonProfilo({
            userId: req.utenteId,
            authKey,
            stremioProfiloId: req.params.id,
            azione: corpo.azione,
            id: corpo.id,
            url: corpo.url,
            abilitato: corpo.abilitato,
            ordine: corpo.ordine,
            force: corpo.force === true,
            dryRun: corpo.dryRun === true
        });
    }));

    router.put('/profilo/profili/:profileId/stremio', ...protetta(async (req) => {
        const authKey = await chiaveStremio(req.utenteId);
        const corpo = body(req);
        return profili.collegaProfilo({
            userId: req.utenteId,
            authKey,
            profileId: req.params.profileId,
            stremioProfiloId: corpo.stremioProfiloId
        });
    }));
}

module.exports = { registraRotteStremio };
