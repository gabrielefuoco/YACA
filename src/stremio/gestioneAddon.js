/**
 * src/stremio/gestioneAddon.js
 *
 * Gestione della collezione addon dell'account Stremio (handoff v6 §1): lettura sanificata,
 * install/aggiorna di YACA, install/aggiorna di un addon generico da URL, abilita/disabilita,
 * riordino, rimozione, salute dei manifest, snapshot e ripristino.
 *
 * **Cosa non esce mai.** `transportUrl` contiene i token di Debrid/Trakt/config: le risposte
 * espongono solo `id`, `nome`, `versione`, `host`, `haConfig`, `abilitato`, `ordine`, `flags`.
 * Le mutazioni si fanno per `id` (`manifest.id`), l'URL resta lato server.
 *
 * **Protezioni (guardrail v6):** manifest validati e sanificati prima della scrittura, dedupe
 * per `transportUrl`, shrink guard (`409 addon_collezione_sospetta` se la nuova collezione
 * dimezza gli addon o li azzera senza `allowCollectionShrink`/`force`), ultima collezione
 * buona tenuta in memoria per riparare letture vuote/403 transitorie, snapshot locale prima
 * di ogni scrittura, URL manifest validate contro SSRF.
 */
const axios = require('axios');
const { isAllowedUrl } = require('../infra/helpers');
const api = require('./accountApi');
const { ErroreStremio } = api;
const snapshotStore = require('./snapshotStremio');

const ADDON_ID = 'org.stremio.yaca.catalog';
const MANIFEST_TIMEOUT_MS = 12000;
const MANIFEST_MAX_BYTES = 512 * 1024;

// Ultima collezione buona per account (in memoria): serve a non scambiare un 403/lettura
// vuota transitoria per «collezione vuota» e a ripristinarla.
const ultimaBuona = new Map();

function clone(valore) {
    return valore === undefined || valore === null ? valore : JSON.parse(JSON.stringify(valore));
}

function erroreNonValido(message) {
    return new ErroreStremio('richiesta_non_valida', message, { status: 400 });
}

function erroreNonTrovato(message) {
    return new ErroreStremio('non_trovato', message, { status: 404 });
}

// --- Sanificazione -------------------------------------------------------

function hostDaUrl(url) {
    try {
        return new URL(String(url)).hostname || null;
    } catch (_err) {
        return null;
    }
}

/** `haConfig`: l'URL installata porta una configurazione (query o path oltre `/manifest.json`). */
function haConfigDaUrl(url) {
    try {
        const u = new URL(String(url));
        if (u.search) return true;
        const segmenti = u.pathname.replace(/\/manifest\.json$/i, '').split('/').filter(Boolean);
        return segmenti.length > 0;
    } catch (_err) {
        return false;
    }
}

function sanificaFlags(flags) {
    const f = flags && typeof flags === 'object' ? flags : {};
    return {
        official: f.official === true,
        protected: f.protected === true,
        disabled: f.disabled === true
    };
}

/** Vista sanificata di un addon: nessun URL, nessun token. */
function sanificaAddon(addon, ordine = 0) {
    const manifest = addon?.manifest && typeof addon.manifest === 'object' ? addon.manifest : {};
    const flags = sanificaFlags(addon?.flags);
    return {
        id: typeof manifest.id === 'string' && manifest.id ? manifest.id : null,
        nome: typeof manifest.name === 'string' ? manifest.name : '',
        versione: typeof manifest.version === 'string' ? manifest.version : null,
        host: hostDaUrl(addon?.transportUrl),
        haConfig: haConfigDaUrl(addon?.transportUrl),
        abilitato: flags.disabled !== true,
        ordine,
        flags
    };
}

function sanificaCollezione(addons) {
    return (Array.isArray(addons) ? addons : []).map((a, i) => sanificaAddon(a, i));
}

function stringa(v, max = 300) {
    return typeof v === 'string' ? v.slice(0, max) : null;
}

function stringhe(valore, max = 40) {
    return Array.isArray(valore)
        ? valore.filter(v => typeof v === 'string' && v.length > 0).slice(0, max)
        : [];
}

/** Campi minimi di un manifest Stremio valido (id/name/version/types/resources). */
function validaManifest(manifest) {
    if (!manifest || typeof manifest !== 'object' || Array.isArray(manifest)) {
        return 'manifest non è un oggetto JSON';
    }
    if (typeof manifest.id !== 'string' || !manifest.id.trim()) return 'manifest.id mancante';
    if (typeof manifest.name !== 'string' || !manifest.name.trim()) return 'manifest.name mancante';
    if (typeof manifest.version !== 'string' || !manifest.version.trim()) return 'manifest.version mancante';
    if (!Array.isArray(manifest.types) || manifest.types.length === 0) return 'manifest.types mancante o vuoto';
    if (!Array.isArray(manifest.resources) || manifest.resources.length === 0) return 'manifest.resources mancante o vuoto';
    return null;
}

/**
 * Tiene solo i campi noti del manifest, con tetti di dimensione. Non si copia mai il
 * manifest grezzo (chiavi sconosciute, `__proto__`, stringhe enormi) nella collezione.
 */
function sanificaManifest(manifest) {
    const pulito = {
        id: manifest.id.trim().slice(0, 200),
        name: manifest.name.trim().slice(0, 200),
        version: manifest.version.trim().slice(0, 60),
        description: stringa(manifest.description, 2000) || '',
        types: stringhe(manifest.types, 20),
        resources: stringhe(manifest.resources, 40),
        idPrefixes: stringhe(manifest.idPrefixes, 20)
    };
    if (Array.isArray(manifest.catalogs)) pulito.catalogs = clone(manifest.catalogs).slice(0, 200);
    if (Array.isArray(manifest.addonCatalogs)) pulito.addonCatalogs = clone(manifest.addonCatalogs).slice(0, 50);
    if (typeof manifest.logo === 'string') pulito.logo = manifest.logo.slice(0, 1000);
    if (typeof manifest.background === 'string') pulito.background = manifest.background.slice(0, 1000);
    if (typeof manifest.contactEmail === 'string') pulito.contactEmail = manifest.contactEmail.slice(0, 200);
    if (manifest.behaviorHints && typeof manifest.behaviorHints === 'object') pulito.behaviorHints = clone(manifest.behaviorHints);
    if (manifest.config && typeof manifest.config === 'object') pulito.config = clone(manifest.config);
    if (typeof manifest.configurationURL === 'string') pulito.configurationURL = manifest.configurationURL.slice(0, 1000);
    return pulito;
}

/** Valida l'URL di un manifest contro SSRF: solo http(s), niente localhost/IP private. */
function validaUrlManifest(url) {
    if (typeof url !== 'string' || !url.trim()) return 'url mancante';
    let parsed;
    try {
        parsed = new URL(url.trim());
    } catch (_err) {
        return 'url non valida';
    }
    if (parsed.protocol !== 'http:' && parsed.protocol !== 'https:') return 'schema non consentito (solo http/https)';
    if (!/\/manifest\.json$/i.test(parsed.pathname)) return "l'url deve puntare a un manifest.json";
    if (!isAllowedUrl(parsed.href)) return 'host non consentito (localhost o rete privata)';
    return null;
}

async function scaricaManifest(url) {
    let risposta;
    try {
        risposta = await axios.get(url, {
            timeout: MANIFEST_TIMEOUT_MS,
            maxContentLength: MANIFEST_MAX_BYTES,
            maxRedirects: 3,
            validateStatus: s => s >= 200 && s < 300
        });
    } catch (err) {
        const stato = err?.response?.status;
        throw new ErroreStremio(
            'stremio_non_disponibile',
            stato
                ? `Il manifest non risponde (HTTP ${stato}).`
                : 'Il manifest non è raggiungibile.',
            { status: 502 }
        );
    }
    const manifest = risposta?.data;
    const problema = validaManifest(manifest);
    if (problema) throw erroreNonValido(`Manifest non valido: ${problema}.`);
    return manifest;
}

// --- Lettura affidabile e scrittura protetta -----------------------------

function leggiCache(userId) {
    return ultimaBuona.get(String(userId)) || null;
}

function scriviCache(userId, addons) {
    ultimaBuona.set(String(userId), clone(addons));
}

/** Solo per i test: azzera la memoria dell'ultima collezione buona. */
function dimenticaCache(userId = null) {
    if (userId === null || userId === undefined) ultimaBuona.clear();
    else ultimaBuona.delete(String(userId));
}

/**
 * Legge la collezione con l'ultima buona come rete di sicurezza.
 * - lettura ok e non vuota → aggiorna la cache;
 * - lettura `null`/vuota o 403 transitoria con cache presente → riprova a ripristinare la
 *   collezione buona su Stremio e restituisce quella (`daCache: true`, `riparata: true`);
 * - nessuna cache → `{ addons: null }` (collezione corrotta) o errore.
 */
async function leggiAffidabile({ userId, authKey, aggiorna = false }) {
    const cache = leggiCache(userId);
    try {
        const { addons } = await api.leggiCollezioneAddon(authKey, { aggiorna });
        if (Array.isArray(addons) && addons.length > 0) {
            scriviCache(userId, addons);
            return { addons, daCache: false };
        }
        if (!cache || cache.length === 0) {
            return { addons: Array.isArray(addons) ? addons : null, daCache: false };
        }
        // Lettura vuota o corrotta ma esiste una collezione buona: la si ripristina.
        await api.scriviCollezioneAddon(authKey, clone(cache)).catch(() => {});
        return { addons: clone(cache), daCache: true, riparata: true };
    } catch (err) {
        if (cache && cache.length > 0 && err?.code !== 'stremio_credenziale_rifiutata') {
            return { addons: clone(cache), daCache: true, erroreLettura: err.message };
        }
        throw err;
    }
}

function collezioneScrivibile(letto) {
    if (!letto || !Array.isArray(letto.addons)) {
        throw new ErroreStremio(
            'addon_collezione_sospetta',
            "La collezione addon dell'account è illeggibile (addons: null). Ripararla esplicitamente prima di scrivere.",
            { status: 409 }
        );
    }
    if (letto.daCache) {
        throw new ErroreStremio(
            'addon_collezione_sospetta',
            "Stremio non ha restituito la collezione reale (lettura vuota o rifiutata): scrittura bloccata per non sovrascrivere gli addon.",
            { status: 409 }
        );
    }
    return letto.addons;
}

/**
 * Shrink guard: blocca una collezione che azzera gli addon o ne lascia meno di metà.
 * Si supera solo con `allowCollectionShrink: true` (o `force: true` sulla rimozione).
 */
function violaShrinkGuard(prima, dopo) {
    if (!Array.isArray(prima) || prima.length === 0) return false;
    if (!Array.isArray(dopo) || dopo.length === 0) return true;
    return dopo.length < Math.ceil(prima.length / 2);
}

function riepilogoCollezione(addons) {
    const elenco = Array.isArray(addons) ? addons : [];
    return {
        totale: elenco.length,
        disabilitati: elenco.filter(a => a?.flags?.disabled === true).length
    };
}

/**
 * Scrive la nuova collezione: shrink guard → snapshot → `addonCollectionSet` → cache.
 */
async function scriviCollezioneProtetta({ userId, authKey, prima, dopo, causa, allowCollectionShrink = false }) {
    if (violaShrinkGuard(prima, dopo) && allowCollectionShrink !== true) {
        throw new ErroreStremio(
            'addon_collezione_sospetta',
            "La nuova collezione rimuoverebbe troppi addon rispetto all'ultima buona: confermare con allowCollectionShrink (o force).",
            { status: 409, details: { prima: prima.length, dopo: dopo.length } }
        );
    }
    const snapshot = await snapshotStore.creaSnapshot({
        owner: userId,
        tipo: 'addon',
        causa,
        riepilogo: riepilogoCollezione(prima),
        dati: { addons: clone(prima) }
    });
    await api.scriviCollezioneAddon(authKey, dopo);
    scriviCache(userId, dopo);
    return snapshot;
}

// --- Stato YACA ----------------------------------------------------------

function versioneManifestYaca(configVersion = null) {
    const { VERSIONE_MANIFEST } = require('./manifest');
    return configVersion ? `${VERSIONE_MANIFEST}+${configVersion}` : VERSIONE_MANIFEST;
}

async function statoYaca({ userId, addons }) {
    let configVersion;
    try {
        const UserConfig = require('../models/UserConfig');
        const userConfig = await UserConfig.resolveUserConfig(userId);
        configVersion = userConfig?.configVersion || null;
    } catch (_err) {
        configVersion = null;
    }
    const versioneUltima = versioneManifestYaca(configVersion);
    const installato = (Array.isArray(addons) ? addons : []).find(a => a?.manifest?.id === ADDON_ID);
    const versioneInstallata = installato?.manifest?.version || null;
    return {
        installato: Boolean(installato),
        versioneInstallata,
        versioneUltima,
        aggiornabile: Boolean(installato) && versioneInstallata !== versioneUltima
    };
}

// --- Operazioni ----------------------------------------------------------

async function elencaAddon({ userId, authKey }) {
    const letto = await leggiAffidabile({ userId, authKey });
    const addons = Array.isArray(letto.addons) ? letto.addons : [];
    return {
        addon: sanificaCollezione(addons),
        yaca: await statoYaca({ userId, addons }),
        ...(letto.daCache ? { avviso: 'collezione da ultima copia buona' } : {}),
        ...(letto.addons === null ? { collezioneCorrotta: true } : {})
    };
}

function urlManifestYaca({ hostUrl, userId, configVersion }) {
    const base = String(hostUrl || '').replace(/\/+$/, '');
    const handle = encodeURIComponent(String(userId));
    return configVersion
        ? `${base}/${handle}/${encodeURIComponent(configVersion)}/manifest.json`
        : `${base}/${handle}/manifest.json`;
}

/**
 * Installa o aggiorna YACA nella collezione dell'account. Il manifest si costruisce
 * in-process (dentro il container l'hostname pubblico non è risolvibile via DNS) e, se YACA
 * è già installato, si preservano posizione e URL installata.
 */
async function installaOAggiornaYaca({ userId, authKey, hostUrl }) {
    const UserConfig = require('../models/UserConfig');
    const { buildManifest } = require('./manifest');
    const { resolveProfileShelves } = require('./shelvesResolver');

    const userConfig = await UserConfig.resolveUserConfig(userId);
    if (!userConfig) throw erroreNonTrovato('Configurazione utente non trovata.');
    const handle = userConfig.userId || userId;
    const configVersion = userConfig.configVersion || null;
    const manifestUrl = urlManifestYaca({ hostUrl, userId: handle, configVersion });

    let shelves;
    try {
        shelves = await resolveProfileShelves({ userConfig });
    } catch (_err) {
        shelves = [];
    }
    const manifest = buildManifest(userConfig, String(hostUrl || '').replace(/\/+$/, ''), handle, { shelves });

    const letto = await leggiAffidabile({ userId, authKey });
    const addons = collezioneScrivibile(letto);
    const dopo = clone(addons);
    const idx = dopo.findIndex(a => a?.manifest?.id === ADDON_ID);
    const eraInstallato = idx !== -1;
    const versionePrecedente = eraInstallato ? (dopo[idx]?.manifest?.version || null) : null;

    if (eraInstallato) {
        dopo[idx] = {
            ...dopo[idx],
            manifest: sanificaManifest(manifest),
            flags: sanificaFlags(dopo[idx].flags)
        };
    } else {
        dopo.push({
            transportUrl: manifestUrl,
            transportName: 'http',
            manifest: sanificaManifest(manifest),
            flags: { official: false, protected: false }
        });
    }

    const snapshot = await scriviCollezioneProtetta({
        userId,
        authKey,
        prima: addons,
        dopo,
        causa: eraInstallato ? 'aggiorna-yaca' : 'installa-yaca'
    });

    return {
        success: true,
        azione: eraInstallato ? 'aggiornato' : 'installato',
        id: ADDON_ID,
        nome: dopo[eraInstallato ? idx : dopo.length - 1].manifest.name,
        versionePrecedente,
        versione: dopo[eraInstallato ? idx : dopo.length - 1].manifest.version,
        snapshot
    };
}

async function installaAddonDaUrl({ userId, authKey, url, dryRun = false }) {
    const problema = validaUrlManifest(url);
    if (problema) throw erroreNonValido(`URL manifest non valida: ${problema}.`);
    const urlPulita = url.trim();

    const manifestGrezzo = await scaricaManifest(urlPulita);
    const manifest = sanificaManifest(manifestGrezzo);

    const letto = await leggiAffidabile({ userId, authKey });
    const addons = Array.isArray(letto.addons) ? clone(letto.addons) : [];
    const indicePerUrl = addons.findIndex(a => a?.transportUrl === urlPulita);
    const indicePerId = addons.findIndex(a => a?.manifest?.id === manifest.id);
    const indice = indicePerUrl !== -1 ? indicePerUrl : indicePerId;
    const anteprima = {
        id: manifest.id,
        nome: manifest.name,
        versione: manifest.version,
        giaInstallato: indice !== -1,
        azione: indice !== -1 ? 'aggiorna' : 'installa',
        host: hostDaUrl(urlPulita)
    };

    if (dryRun === true) {
        return { dryRun: true, anteprima };
    }

    const dopo = clone(collezioneScrivibile(letto));
    if (indice !== -1) {
        dopo[indice] = {
            ...dopo[indice],
            transportUrl: urlPulita,
            manifest,
            flags: sanificaFlags(dopo[indice].flags)
        };
    } else {
        dopo.push({
            transportUrl: urlPulita,
            transportName: 'http',
            manifest,
            flags: { official: false, protected: false }
        });
    }

    const snapshot = await scriviCollezioneProtetta({
        userId,
        authKey,
        prima: addons,
        dopo,
        causa: indice !== -1 ? 'aggiorna-addon' : 'installa-addon'
    });
    return { success: true, anteprima, snapshot };
}

function trovaIndiceAddon(addons, id) {
    if (typeof id !== 'string' || !id.trim()) return -1;
    return (Array.isArray(addons) ? addons : []).findIndex(a => a?.manifest?.id === id.trim());
}

async function aggiornaAddon({ userId, authKey, id }) {
    const letto = await leggiAffidabile({ userId, authKey });
    const addons = collezioneScrivibile(letto);
    const idx = trovaIndiceAddon(addons, id);
    if (idx === -1) throw erroreNonTrovato(`Addon non trovato: ${id}.`);

    const corrente = addons[idx];
    const problema = validaUrlManifest(corrente?.transportUrl);
    if (problema) throw erroreNonValido(`URL dell'addon non ricontrollabile: ${problema}.`);
    const manifestGrezzo = await scaricaManifest(corrente.transportUrl);
    const manifest = sanificaManifest(manifestGrezzo);

    const dopo = clone(addons);
    dopo[idx] = {
        ...dopo[idx],
        manifest,
        flags: sanificaFlags(dopo[idx].flags)
    };
    const snapshot = await scriviCollezioneProtetta({
        userId,
        authKey,
        prima: addons,
        dopo,
        causa: `aggiorna-manifest:${id}`
    });
    return {
        success: true,
        id: manifest.id,
        daVersione: corrente?.manifest?.version || null,
        aVersione: manifest.version,
        snapshot
    };
}

async function modificaAddon({ userId, authKey, id, abilitato, ordine }) {
    if (abilitato === undefined && ordine === undefined) {
        throw erroreNonValido('Serve almeno un campo fra `abilitato` e `ordine`.');
    }
    if (abilitato !== undefined && typeof abilitato !== 'boolean') {
        throw erroreNonValido('`abilitato` deve essere booleano.');
    }
    const letto = await leggiAffidabile({ userId, authKey });
    const addons = collezioneScrivibile(letto);
    const idx = trovaIndiceAddon(addons, id);
    if (idx === -1) throw erroreNonTrovato(`Addon non trovato: ${id}.`);

    const dopo = clone(addons);
    if (abilitato !== undefined) {
        // Stremio non ha un campo «disabled» ufficiale nella collezione: si usa `flags.disabled`
        // (stessa convenzione di AIOManager) preservando gli altri flag.
        const flags = sanificaFlags(dopo[idx].flags);
        if (abilitato) delete flags.disabled;
        else flags.disabled = true;
        dopo[idx] = { ...dopo[idx], flags };
    }
    if (ordine !== undefined) {
        if (!Number.isInteger(ordine) || ordine < 0 || ordine >= dopo.length) {
            throw erroreNonValido(`\`ordine\` deve essere un intero tra 0 e ${dopo.length - 1}.`);
        }
        const [voce] = dopo.splice(idx, 1);
        dopo.splice(ordine, 0, voce);
    }

    const snapshot = await scriviCollezioneProtetta({
        userId,
        authKey,
        prima: addons,
        dopo,
        causa: `modifica-addon:${id}`
    });
    const ordineFinale = dopo.findIndex(a => a?.manifest?.id === id);
    return {
        success: true,
        addon: sanificaAddon(dopo[ordineFinale], ordineFinale),
        snapshot
    };
}

async function rimuoviAddon({ userId, authKey, id, force = false }) {
    const letto = await leggiAffidabile({ userId, authKey });
    const addons = collezioneScrivibile(letto);
    const idx = trovaIndiceAddon(addons, id);
    if (idx === -1) throw erroreNonTrovato(`Addon non trovato: ${id}.`);

    const dopo = clone(addons);
    dopo.splice(idx, 1);
    const snapshot = await scriviCollezioneProtetta({
        userId,
        authKey,
        prima: addons,
        dopo,
        causa: `rimuovi-addon:${id}`,
        allowCollectionShrink: force === true
    });
    return {
        success: true,
        rimosso: id,
        totalePrima: addons.length,
        totaleDopo: dopo.length,
        snapshot
    };
}

/** Ripara una collezione corrotta (`addons: null`) scrivendo una collezione vuota richiesta. */
async function riparaCollezioneVuota({ userId, authKey, conferma = false }) {
    if (conferma !== true) {
        throw erroreNonValido('Serve `conferma: true` per azzerare una collezione corrotta.');
    }
    const snapshot = await snapshotStore.creaSnapshot({
        owner: userId,
        tipo: 'addon',
        causa: 'ripara-collezione-vuota',
        riepilogo: { totale: 0 },
        dati: { addons: null }
    });
    await api.scriviCollezioneAddon(authKey, []);
    scriviCache(userId, []);
    return { success: true, totale: 0, snapshot };
}

async function saluteAddon({ userId, authKey }) {
    const letto = await leggiAffidabile({ userId, authKey });
    const addons = Array.isArray(letto.addons) ? letto.addons : [];

    const esiti = await Promise.all(addons.map(async (addon, ordine) => {
        const base = sanificaAddon(addon, ordine);
        if (!base.id) return { ...base, ok: false, errore: 'manifest senza id' };
        const problemaUrl = validaUrlManifest(addon?.transportUrl);
        if (problemaUrl) return { ...base, ok: false, errore: problemaUrl };
        try {
            const remoto = await scaricaManifest(addon.transportUrl);
            return {
                ...base,
                ok: true,
                versioneRemota: typeof remoto.version === 'string' ? remoto.version : null,
                aggiornabile: remoto.version !== base.versione
            };
        } catch (err) {
            return { ...base, ok: false, errore: err?.message || 'manifest non raggiungibile' };
        }
    }));
    return { addon: esiti };
}

// --- Snapshot ------------------------------------------------------------

async function creaSnapshotAddon({ userId, authKey, causa = 'manuale' }) {
    const letto = await leggiAffidabile({ userId, authKey });
    const addons = Array.isArray(letto.addons) ? letto.addons : [];
    return snapshotStore.creaSnapshot({
        owner: userId,
        tipo: 'addon',
        causa,
        riepilogo: riepilogoCollezione(addons),
        dati: { addons: clone(addons) }
    });
}

async function elencaSnapshotAddon({ userId, limit = 20 }) {
    return snapshotStore.elencaSnapshot({ owner: userId, tipo: 'addon', limit });
}

async function ripristinaSnapshotAddon({ userId, authKey, snapshotId }) {
    const snapshot = await snapshotStore.leggiSnapshot({ owner: userId, id: snapshotId });
    if (!snapshot || snapshot.tipo !== 'addon') throw erroreNonTrovato(`Snapshot non trovato: ${snapshotId}.`);
    const addons = snapshot?.dati?.addons;
    if (!Array.isArray(addons)) {
        throw erroreNonValido('Lo snapshot non contiene una collezione addon ripristinabile.');
    }

    let prima;
    try {
        const { addons: correnti } = await api.leggiCollezioneAddon(authKey);
        prima = Array.isArray(correnti) ? correnti : [];
    } catch (_err) {
        prima = [];
    }
    await snapshotStore.creaSnapshot({
        owner: userId,
        tipo: 'addon',
        causa: `pre-ripristino:${snapshotId}`,
        riepilogo: riepilogoCollezione(prima),
        dati: { addons: clone(prima) }
    });
    await api.scriviCollezioneAddon(authKey, clone(addons));
    scriviCache(userId, addons);
    return {
        success: true,
        ripristinato: snapshotId,
        totale: addons.length,
        addon: sanificaCollezione(addons)
    };
}

module.exports = {
    ADDON_ID,
    ErroreStremio,
    sanificaAddon,
    sanificaCollezione,
    sanificaManifest,
    validaManifest,
    validaUrlManifest,
    scaricaManifest,
    violaShrinkGuard,
    leggiAffidabile,
    dimenticaCache,
    versioneManifestYaca,
    statoYaca,
    elencaAddon,
    urlManifestYaca,
    installaOAggiornaYaca,
    installaAddonDaUrl,
    aggiornaAddon,
    modificaAddon,
    rimuoviAddon,
    riparaCollezioneVuota,
    saluteAddon,
    creaSnapshotAddon,
    elencaSnapshotAddon,
    ripristinaSnapshotAddon
};
