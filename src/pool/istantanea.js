/**
 * src/pool/istantanea.js
 *
 * Il ponte fra la **home corrente** compilata (ticket 12–16) e la home servita a Stremio.
 *
 * Perché un modulo a parte: pool, resolver del manifest e catalog handler devono
 * leggere la stessa regola — quali righe valgono, con quali nomi e in che ordine —
 * senza duplicarla. La home si legge SOLO dalla porta pubblica di `src/cura`
 * (`homeCorrente`), mai dai modelli Mongo del modulo cura.
 *
 * Regole di prodotto applicate qui:
 * - la cura è viva solo con `AGENT_API=on`; spento il flag il comportamento è quello
 *   di oggi (nessuna lettura della home, nessuna invalidazione globale);
 * - una riga spenta non si serve né si dichiara;
 * - uno scaffale senza titoli non si dichiara (regola esistente, ticket 17);
 * - l'ordine è quello dichiarato dalla home (`ordine`), mai ricalcolato.
 *
 * **Token di cache (handoff v7).** Non esiste più un id opaco `ist_…`: il token che
 * distingue una compilazione dall'altra è `compilataIl` (ISO) del documento corrente,
 * usato SOLO nelle chiavi di cache interne e mai nelle risposte.
 */

/** Il flag dell'API agente si legge a ogni chiamata: in test si accende/spegne senza riavvio. */
function flagAgenteAcceso() {
    return process.env.AGENT_API === 'on';
}

/**
 * Legge la home corrente di un profilo, solo se il flag dell'API agente è acceso.
 * Un guasto di lettura non deve far cadere Stremio: si degrada al comportamento di oggi.
 *
 * @param {{userId?: string, profileId?: string}} params
 * @returns {Promise<{compilataIl: Date, righe: Array<object>}|null>}
 */
async function leggiHomeCorrente({ userId = null, profileId = null } = {}) {
    if (!flagAgenteAcceso() || !userId || !profileId) return null;
    try {
        const cura = require('../cura');
        if (!cura || typeof cura.homeCorrente !== 'function') return null;
        return await cura.homeCorrente({ userId, profileId });
    } catch (err) {
        console.warn('[Home] lettura della home corrente fallita, resto sulla home di oggi:', err?.message || err);
        return null;
    }
}

/** Normalizza un medium dell'istantanea (`movie`/`series`, accettando `tv`/`film`). */
function normalizzaMedium(medium, catalogId = null) {
    const m = medium ? String(medium).toLowerCase() : '';
    if (m === 'series' || m === 'tv') return 'series';
    if (m === 'movie' || m === 'film' || m === 'movies') return 'movie';
    const cid = String(catalogId || '');
    if (cid.endsWith('_series') || cid.endsWith('_tv')) return 'series';
    return 'movie';
}

/**
 * Le righe servibili dell'istantanea, nell'ordine dato: accese e con almeno un titolo.
 * Il sort è totale (a parità di ordine decide l'indice originale) così due letture
 * danno lo stesso manifest.
 */
function righeServibili(istantanea) {
    const righe = Array.isArray(istantanea?.righe) ? istantanea.righe : [];
    return righe
        .map((riga, idx) => ({ riga, idx }))
        .filter(({ riga }) => riga && typeof riga === 'object')
        .filter(({ riga }) => riga.stato !== 'spenta' && !riga.nascosta)
        .filter(({ riga }) => Array.isArray(riga.titoli) && riga.titoli.length > 0)
        .sort((a, b) => {
            const oa = Number(a.riga.ordine);
            const ob = Number(b.riga.ordine);
            const na = Number.isFinite(oa) ? oa : Infinity;
            const nb = Number.isFinite(ob) ? ob : Infinity;
            return (na - nb) || (a.idx - b.idx);
        })
        .map(({ riga }) => riga);
}

/**
 * Una riga dell'istantanea nella forma di scaffale che manifest e UI già consumano.
 * `slot` porta l'`ordine` dichiarato: il manifest ordina per `slot` e i nomi sono
 * quelli dati dalla cura (o dal motore), mai riscritti qui.
 */
function shelfDaRiga(riga, idx = 0) {
    const medium = normalizzaMedium(riga?.medium, riga?.catalog_id);
    const ordine = Number(riga?.ordine);
    const slot = Number.isFinite(ordine) && ordine > 0 ? ordine : (idx + 1);
    const nome = riga?.nome || 'Scaffale';
    const semi = Array.isArray(riga?.semi) ? riga.semi : [];
    return {
        catalog_id: riga?.catalog_id || `yaca_${riga?.rowId || idx}_${medium}`,
        nome,
        nome_display: nome,
        nome_fonte: riga?.origine || null,
        confidenza: null,
        medium,
        slot,
        rowId: riga?.rowId || null,
        origine: riga?.origine || null,
        stato: riga?.stato || 'accesa',
        anime: false,
        semi_rappresentativi: [],
        semi_membri: semi.map((tmdbId) => ({ tmdbId: Number(tmdbId) }))
    };
}

/** Tutte le righe servibili dell'istantanea, già in forma di scaffale e in ordine. */
function shelvesDaSnapshot(istantanea) {
    return righeServibili(istantanea).map((riga, idx) => shelfDaRiga(riga, idx));
}

/** Il token di cache della home (oggetto o stringa): `compilataIl` in ISO, `null` se assente. */
function tokenHome(home) {
    if (!home) return null;
    if (typeof home === 'string') return home;
    const quando = home.compilataIl;
    if (!quando) return null;
    const d = quando instanceof Date ? quando : new Date(quando);
    return Number.isNaN(d.getTime()) ? null : d.toISOString();
}

module.exports = {
    flagAgenteAcceso,
    leggiHomeCorrente,
    normalizzaMedium,
    righeServibili,
    shelfDaRiga,
    shelvesDaSnapshot,
    tokenHome
};
