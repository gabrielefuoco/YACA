/**
 * src/stremio/manifestStato.js
 *
 * Stato leggibile del manifest servito a Stremio e refresh forzato (handoff v8 §4).
 *
 * Perché esiste: dopo aver attivato dei cataloghi l'agente non aveva modo di sapere cosa il
 * manifest dichiarava davvero né di forzare il client Stremio a rifare il fetch (l'URL del
 * manifest porta `configVersion`, che Stremio mette in cache). Qui:
 *  - `statoManifest` costruisce il manifest in-process (stessa funzione del serving) e ne
 *    restituisce la forma sanificata: nessun URL con token;
 *  - `forzaRefreshManifest` alza `configVersion` (nuovo id) e riscrive l'addon nella
 *    collezione Stremio, stesso percorso di `ManifestReconciler` / `aggiorna_yaca`.
 */
const { nanoid } = require('nanoid');
const AddonConfig = require('../models/AddonConfig');
const UserConfig = require('../models/UserConfig');
const { accountDi } = require('../configurazione');

function hostDaUrl(url) {
    try { return new URL(String(url)).hostname || null; } catch (_err) { return null; }
}

async function documentoAddon(uuid) {
    if (!uuid) return null;
    const query = AddonConfig.findOne({ uuid });
    return query && typeof query.lean === 'function' ? await query.lean() : await query;
}

async function statoManifest({ userId, hostUrl = 'http://localhost:7000' }) {
    const userConfig = await UserConfig.resolveUserConfig(userId);
    if (!userConfig) {
        const err = new Error('Configurazione utente non trovata.');
        err.code = 'non_trovato';
        err.status = 404;
        throw err;
    }
    const { buildManifest } = require('./manifest');
    const { resolveProfileShelves } = require('./shelvesResolver');
    let shelves = [];
    try {
        shelves = await resolveProfileShelves({ userConfig });
    } catch (_err) {
        shelves = [];
    }
    const handle = userConfig.userId || userId;
    const manifest = buildManifest(userConfig, String(hostUrl).replace(/\/+$/, ''), handle, { shelves });

    const account = await accountDi(userId).catch(() => null);
    const doc = await documentoAddon(account?.addonUuid || null);

    let ultimaCompilazione = null;
    try {
        const HomeCompilata = require('../cura/models/HomeCompilata');
        const { risolviProfiloAttivo } = require('../profile');
        const profiloAttivo = risolviProfiloAttivo({ userConfig });
        const query = HomeCompilata.findOne({ owner: String(userId), profilo: String(profiloAttivo) });
        const home = query && typeof query.lean === 'function' ? await query.lean() : await query;
        ultimaCompilazione = home?.compilataIl ? new Date(home.compilataIl).toISOString() : null;
    } catch (_err) { ultimaCompilazione = null; }

    const fetchClient = doc?.config?.ultimoFetchManifest;
    return {
        configVersion: userConfig.configVersion || null,
        versione: manifest.version || null,
        cataloghi: (Array.isArray(manifest.catalogs) ? manifest.catalogs : []).map(c => ({
            id: c.id,
            type: c.type,
            nome: c.name
        })),
        totale: Array.isArray(manifest.catalogs) ? manifest.catalogs.length : 0,
        ultimaCompilazione,
        addonUrlHost: hostDaUrl(hostUrl),
        ...(fetchClient && fetchClient.il ? {
            ultimoFetchClient: {
                il: fetchClient.il instanceof Date ? fetchClient.il.toISOString() : fetchClient.il,
                userAgent: fetchClient.userAgent || null
            }
        } : {})
    };
}

async function forzaRefreshManifest({ userId, authKey, hostUrl = 'http://localhost:7000' }) {
    const account = await accountDi(userId).catch(() => null);
    const uuid = account?.addonUuid || null;
    const doc = await documentoAddon(uuid);
    if (!doc) {
        const err = new Error('Configurazione utente non trovata.');
        err.code = 'non_trovato';
        err.status = 404;
        throw err;
    }
    const configVersionPrima = doc.config?.configVersion || null;
    const configVersionDopo = nanoid(8);
    await AddonConfig.updateOne(
        { uuid },
        {
            $set: {
                'config.configVersion': configVersionDopo,
                'config.pendingStremioResync': true
            }
        }
    );

    // Stesso percorso di `aggiorna_yaca`: manifest costruito in-process e URL con la nuova
    // configVersion scritta nella collezione addon dell'account.
    const base = String(hostUrl).replace(/\/+$/, '');
    const handle = encodeURIComponent(String(userId));
    const manifestUrl = `${base}/${handle}/${encodeURIComponent(configVersionDopo)}/manifest.json`;
    let riscritto = false;
    if (authKey) {
        try {
            const { updateStremioAddonCollection } = require('./collection');
            const esito = await updateStremioAddonCollection(authKey, manifestUrl);
            riscritto = Boolean(esito?.success);
            if (riscritto) {
                await AddonConfig.updateOne({ uuid }, { $set: { 'config.pendingStremioResync': false } }).catch(() => {});
            }
        } catch (_err) {
            riscritto = false;
        }
    }
    return { configVersionPrima, configVersionDopo, riscritto };
}

module.exports = { statoManifest, forzaRefreshManifest };
