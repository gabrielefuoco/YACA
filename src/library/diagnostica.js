/**
 * src/library/diagnostica.js
 *
 * Normalizzazione e diagnostica degli item di libreria (handoff-v4 ticket 04, handoff-v5 ticket 03).
 *
 * Perché vive qui: sia `GET /api/profilo/libreria` sia `GET /api/agent/v1/state`
 * (`risoluzioniSospette`) devono applicare le STESSE regole di normalizzazione, di
 * applicazione degli override (`ProfileSeedRule`) e di segnalazione dei problemi
 * (`doppio-prefisso`, `kitsu-senza-mappa`, `imdb-non-mappato`, `id-non-risolto`,
 * `tipo-incoerente`, `titolo-ambiguo`, `ignorato-come-seme`).
 *
 * Nota su `ignora_seme`: ignorare un seme esclude il titolo dai gusti (`/seeds`, `/state.semi`,
 * righe e motore), ma l'item **resta visibile in libreria** (non si cancella la libreria
 * Stremio per un'esclusione di gusto). `calcolaRisoluzioniSospette` lo cita comunque così
 * l'agente sa che l'item è ancora lì e può decidere se fare `override` o `DELETE`.
 */
const { normalizeTitle } = require('./identity');
const { leggiLibreria } = require('./reader');
const { leggiRegoleSemi } = require('./signals');
const { risolviAddonUuid } = require('./seeds');

const CHIAVE_CANONICA_RE = /^(movie|tv):([1-9]\d*)$/i;

/**
 * Gravità dei motivi di risoluzione (handoff v8 §8): un titolo con titolo/anno corretti e solo
 * l'id di provenienza non mappato (IMDb/kitsu) non richiede intervento; un medium sbagliato o
 * un id ambiguo sì. "errore" = da correggere, "provenienza" = informativo.
 */
const GRAVITA_MOTIVI = Object.freeze({
    'tipo-incoerente': 'errore',
    'doppio-prefisso': 'errore',
    'titolo-ambiguo': 'errore',
    'kitsu-senza-mappa': 'provenienza',
    'imdb-non-mappato': 'provenienza',
    'id-non-risolto': 'provenienza',
    'ignorato-come-seme': 'provenienza'
});

function gravitaDiMotivo(motivo) {
    return GRAVITA_MOTIVI[String(motivo || '')] || 'provenienza';
}

/**
 * Carica l'indice locale in modo difensivo (nei test senza parquet può mancare o essere mockato).
 */
function caricaIndice() {
    try {
        const indice = require('../indice');
        return indice && typeof indice.getById === 'function' ? indice : null;
    } catch (_err) {
        return null;
    }
}

function estraiGeneriTesto(rawGenres) {
    if (!rawGenres) return '';
    if (Array.isArray(rawGenres)) {
        return rawGenres
            .map(g => (typeof g === 'string' ? g : (g?.name || '')))
            .join(',')
            .toLowerCase();
    }
    return String(rawGenres).toLowerCase();
}

/**
 * Normalizza un elemento di libreria con `itemId` canonico (`movie:<id>`/`tv:<id>`),
 * `tmdbId`, `medium`, `fonte` (`stremio`|`yaca`) e diagnostica `risoluzione: { ok, motivo?, alternative? }`.
 *
 * Preserva un'eventuale `item.risoluzione` salvata in fase di ingest (es. `titolo-ambiguo`
 * con `alternative`), altrimenti calcola la diagnostica strutturale sull'id/tipo.
 */
function normalizzaVoceLibreria(item, rawEffectiveId) {
    const raw = String(rawEffectiveId ?? item?.itemId ?? item?._id ?? '').trim();
    const doppioMatch = /^tmdb:\s*(movie|tv|series):\s*(\d+)$/i.exec(raw);
    const tmdbMatch = /^tmdb:\s*(\d+)$/i.exec(raw);
    const canonicoMatch = /^(movie|tv):(\d+)$/i.exec(raw);
    const numericoMatch = /^(\d+)$/.exec(raw);

    const tmdbIdRaw = item?.tmdbId !== undefined && item?.tmdbId !== null && item?.tmdbId !== ''
        ? Number(item.tmdbId)
        : (doppioMatch ? Number(doppioMatch[2])
            : (tmdbMatch ? Number(tmdbMatch[1])
                : (canonicoMatch ? Number(canonicoMatch[2])
                    : (numericoMatch ? Number(numericoMatch[1]) : null))));
    const tmdbId = Number.isInteger(tmdbIdRaw) && tmdbIdRaw > 0 ? tmdbIdRaw : null;

    const rawType = String(item?.type || '').trim().toLowerCase();
    let medium = null;
    if (doppioMatch) {
        medium = doppioMatch[1].toLowerCase() === 'movie' ? 'movie' : 'tv';
    } else if (canonicoMatch) {
        medium = canonicoMatch[1].toLowerCase();
    } else if (rawType === 'movie') {
        medium = 'movie';
    } else if (rawType === 'tv' || rawType === 'series' || rawType === 'anime') {
        medium = 'tv';
    }

    const fonte = (item?.source === 'yaca' || /^yaca-/i.test(raw)) ? 'yaca' : 'stremio';
    const itemIdCanonico = (tmdbId && medium) ? `${medium}:${tmdbId}` : raw;

    // Se l'ingest ha già salvato una risoluzione esplicita non-ok (es. `titolo-ambiguo` con
    // `alternative`), la manteniamo intatta invece di sovrascriverla con `{ ok: true }`.
    let risoluzione;
    const salvata = item?.risoluzione;
    if (salvata && typeof salvata === 'object' && salvata.ok === false && salvata.motivo) {
        risoluzione = { ...salvata };
    } else if (doppioMatch) {
        risoluzione = { ok: false, motivo: 'doppio-prefisso' };
    } else if (!tmdbId) {
        const motivo = /^kitsu:/i.test(raw) ? 'kitsu-senza-mappa'
            : /^tt\d+/i.test(raw) ? 'imdb-non-mappato'
            : 'id-non-risolto';
        risoluzione = { ok: false, motivo };
    } else {
        risoluzione = { ok: true };
    }

    // Tipo incoerente (es. genere News su un titolo marcato film o anime):
    const generiTesto = estraiGeneriTesto(item?.genres || item?.genre);
    if (risoluzione.ok && (rawType === 'movie' || rawType === 'anime') && /\bnews\b/.test(generiTesto)) {
        risoluzione = { ok: false, motivo: 'tipo-incoerente' };
    }

    const gravita = risoluzione.ok ? null : gravitaDiMotivo(risoluzione.motivo);
    return {
        ...item,
        _id: itemIdCanonico,
        itemId: itemIdCanonico,
        ...(itemIdCanonico !== raw ? { rawItemId: raw } : {}),
        tmdbId,
        medium,
        fonte,
        risoluzione,
        gravita,
        richiedeIntervento: gravita === 'errore'
    };
}

/**
 * Applica gli override per profilo (`ProfileSeedRule`, `kind: 'override'`) alle voci già
 * normalizzate di libreria senza mutare i documenti Stremio raw in archivio.
 *
 * Una voce corretta da override riceve `itemId: a`, `tmdbId`, `medium` aggiornati, conserva
 * `rawItemId` (la chiave originale) e ottiene `risoluzione: { ok: true, override: true }`.
 */
function applicaOverrideLibreria(voci = [], overrides = []) {
    if (!Array.isArray(overrides) || overrides.length === 0) return voci;
    const mappaOverride = new Map();
    for (const ov of overrides) {
        if (ov?.da && ov?.a && CHIAVE_CANONICA_RE.test(ov.a)) {
            mappaOverride.set(String(ov.da).toLowerCase(), ov);
        }
    }
    if (mappaOverride.size === 0) return voci;

    return voci.map(voce => {
        const key = String(voce?.itemId || '').toLowerCase();
        const ov = mappaOverride.get(key);
        if (!ov) return voce;
        const [mediumA, idAStr] = String(ov.a).toLowerCase().split(':');
        const tmdbIdA = Number(idAStr);
        return {
            ...voce,
            _id: `${mediumA}:${tmdbIdA}`,
            itemId: `${mediumA}:${tmdbIdA}`,
            rawItemId: voce.rawItemId || voce.itemId,
            tmdbId: tmdbIdA,
            medium: mediumA,
            override: {
                da: ov.da,
                a: `${mediumA}:${tmdbIdA}`,
                motivo: ov.motivo || null,
                il: ov.il || null
            },
            risoluzione: { ok: true, override: true },
            gravita: null,
            richiedeIntervento: false
        };
    });
}

/**
 * Verifica sull'indice locale il caso di `tipo-incoerente` (es. `tv:12477` genere News
 * quando esiste `movie:12477` — *La tomba delle lucciole* risolto come *Fourth Reading*).
 * In caso positivo valorizza `chiaveSuggerita: 'movie:<id>'` nella risoluzione.
 */
async function arricchisciConTipoIncoerente(voci = []) {
    const indice = caricaIndice();
    if (!indice) return voci;

    const candidate = voci.filter(voce => voce?.risoluzione?.ok && !voce.risoluzione.override && voce.tmdbId && voce.medium === 'tv');
    if (candidate.length === 0) return voci;

    // Batch (handoff v8 §10): una query per tabella invece di 2 per voce candidata.
    const righeTv = new Map();
    const righeFilm = new Map();
    if (typeof indice.getByIds === 'function') {
        try {
            const mappa = await indice.getByIds(candidate.flatMap(voce => ([
                { id: voce.tmdbId, type: 'tv' },
                { id: voce.tmdbId, type: 'movie' }
            ])));
            for (const voce of candidate) {
                righeTv.set(voce.tmdbId, mappa.get(`tv:${voce.tmdbId}`) || null);
                righeFilm.set(voce.tmdbId, mappa.get(`movies:${voce.tmdbId}`) || null);
            }
        } catch (_err) { /* si ricade sotto, voce per voce */ }
    }

    await Promise.all(candidate.map(async voce => {
        try {
            let rigaTv = righeTv.has(voce.tmdbId) ? righeTv.get(voce.tmdbId) : undefined;
            let rigaFilm = righeFilm.has(voce.tmdbId) ? righeFilm.get(voce.tmdbId) : undefined;
            if (rigaTv === undefined) rigaTv = await indice.getById(voce.tmdbId, 'tv');
            const testoGeneri = estraiGeneriTesto(rigaTv?.genres || rigaTv?.genre_names);
            if (!/\bnews\b/.test(testoGeneri)) return;
            if (rigaFilm === undefined) rigaFilm = await indice.getById(voce.tmdbId, 'movie');
            if (rigaFilm) {
                voce.risoluzione = {
                    ok: false,
                    motivo: 'tipo-incoerente',
                    chiaveSuggerita: `movie:${voce.tmdbId}`
                };
                voce.gravita = 'errore';
                voce.richiedeIntervento = true;
            }
        } catch (_err) {}
    }));
    return voci;
}

/**
 * Rileva i titoli ambigui durante l'ingest Stremio (ticket 03 handoff-v5).
 *
 * Caso tipico: *Scrubs* arriva sia come `tv:295778` (revival 2026) sia come `tv:4556`
 * (serie 2001) — stesso titolo normalizzato, schede TMDB diverse. Nessuno dei due viene
 * cancellato o fuso: entrambi restano in libreria ma ricevono
 * `risoluzione: { ok: false, motivo: 'titolo-ambiguo', alternative: [...] }`.
 *
 * Per item privi di `tmdbId` risolvibile assegna `kitsu-senza-mappa`, `imdb-non-mappato`
 * o `id-non-risolto`. Per gli item puliti restituisce `{ ok: true }` così un sync
 * successivo ripulisce eventuali avvisi obsoleti quando l'ambiguità sparisce.
 *
 * @param {Array<object>} items oggetti con `itemId`, `type`, `name`, `year`, `tmdbId`, `removed`
 * @returns {Map<string, {ok: boolean, motivo?: string, alternative?: Array<object>}>} itemId → risoluzione
 */
function rilevaTitoliAmbigui(items = []) {
    const risultato = new Map();
    const attivi = (Array.isArray(items) ? items : []).filter(item => {
        const id = String(item?.itemId || item?._id || '').trim();
        return id && item.removed !== true;
    });

    const perTitolo = new Map();
    for (const item of attivi) {
        const itemId = String(item.itemId || item._id).trim();
        const tmdbNum = item.tmdbId !== undefined && item.tmdbId !== null && item.tmdbId !== ''
            ? Number(item.tmdbId)
            : null;
        const haTmdb = Number.isInteger(tmdbNum) && tmdbNum > 0;
        const rawType = String(item.type || '').trim().toLowerCase();
        const medium = rawType === 'movie' ? 'movie' : 'tv';

        if (!haTmdb) {
            const motivo = /^kitsu:/i.test(itemId) ? 'kitsu-senza-mappa'
                : /^tt\d+/i.test(itemId) ? 'imdb-non-mappato'
                : 'id-non-risolto';
            risultato.set(itemId, { ok: false, motivo });
            continue;
        }

        const titoloNorm = normalizeTitle(item.name);
        if (!titoloNorm) {
            risultato.set(itemId, { ok: true });
            continue;
        }

        const chiaveCanon = `${medium}:${tmdbNum}`;
        if (!perTitolo.has(titoloNorm)) perTitolo.set(titoloNorm, []);
        perTitolo.get(titoloNorm).push({
            itemId,
            chiaveCanon,
            tmdbId: tmdbNum,
            medium,
            name: item.name || null,
            year: item.year !== undefined && item.year !== null && item.year !== ''
                ? String(item.year).slice(0, 4)
                : null
        });
    }

    for (const voci of perTitolo.values()) {
        // Deduplica per identità canonica (medium:tmdbId): due record dello stesso titolo
        // che puntano alla STESSA scheda TMDB sono duplicati (`duplicateOf`), non un'ambiguità
        // fra opere diverse.
        const candidatiPerChiave = new Map();
        for (const v of voci) {
            if (!candidatiPerChiave.has(v.chiaveCanon)) {
                candidatiPerChiave.set(v.chiaveCanon, {
                    itemId: v.chiaveCanon,
                    tmdbId: v.tmdbId,
                    medium: v.medium,
                    name: v.name,
                    year: v.year
                });
            }
        }

        if (candidatiPerChiave.size < 2) {
            for (const v of voci) risultato.set(v.itemId, { ok: true });
            continue;
        }

        const tutti = [...candidatiPerChiave.values()];
        for (const v of voci) {
            const alternative = tutti.filter(c => c.itemId !== v.chiaveCanon);
            risultato.set(v.itemId, {
                ok: false,
                motivo: 'titolo-ambiguo',
                alternative
            });
        }
    }

    return risultato;
}

/**
 * Riassume gli item di libreria con risoluzione sospetta o ignorati come seme, per
 * `GET /api/agent/v1/state` (`risoluzioniSospette`).
 *
 * Scelta dichiarata per `ignora_seme`: l'item ignorato resta visibile in libreria e
 * compare comunque in `risoluzioniSospette` (con `ignorato: true`; se la risoluzione era
 * pulita, con `motivo: 'ignorato-come-seme'`).
 *
 * Degrada silenziosamente a `[]` se Mongo/libreria non sono disponibili o mancano credenziali.
 *
 * @param {{userId?: string, profileId?: string, addonUuid?: string}} params
 * @returns {Promise<Array<{itemId: string, rawItemId: string, titolo: string|null, motivo: string, chiaveSuggerita?: string, alternative?: Array<object>, ignorato?: boolean}>>}
 */
async function calcolaRisoluzioniSospette({ userId, profileId, addonUuid = null } = {}) {
    if (!userId && !addonUuid) return [];
    let uuid = addonUuid;
    if (!uuid) {
        try {
            uuid = await risolviAddonUuid({ userId });
        } catch (_err) {
            uuid = null;
        }
    }
    if (!uuid) return [];

    let items = [];
    try {
        items = await leggiLibreria({ addonUuid: uuid });
        if (!Array.isArray(items)) items = [];
    } catch (_err) {
        return [];
    }
    if (items.length === 0) return [];

    let regole = { ignorati: [], overrides: [] };
    if (userId) {
        try {
            regole = await leggiRegoleSemi({ userId, profileId }) || regole;
        } catch (_err) {
            regole = { ignorati: [], overrides: [] };
        }
    }

    const seen = new Set();
    let voci = [];
    for (const item of items) {
        const effectiveId = String(item?.itemId || item?._id || '').trim();
        if (!effectiveId || seen.has(effectiveId)) continue;
        seen.add(effectiveId);
        voci.push(normalizzaVoceLibreria(item, effectiveId));
    }

    voci = applicaOverrideLibreria(voci, regole.overrides);
    await arricchisciConTipoIncoerente(voci);

    const ignoratiSet = new Set(
        (Array.isArray(regole.ignorati) ? regole.ignorati : [])
            .map(r => (r?.chiave ? String(r.chiave).toLowerCase() : null))
            .filter(Boolean)
    );

    const sospette = [];
    for (const voce of voci) {
        const chiave = String(voce.itemId || '').toLowerCase();
        const chiaveRaw = String(voce.rawItemId || '').toLowerCase();
        const eIgnorato = ignoratiSet.has(chiave) || (chiaveRaw && ignoratiSet.has(chiaveRaw));
        const eSospetto = voce.risoluzione && voce.risoluzione.ok === false;
        if (!eSospetto && !eIgnorato) continue;

        const motivo = eSospetto ? voce.risoluzione.motivo : 'ignorato-come-seme';
        const gravita = gravitaDiMotivo(motivo);
        const voceSospetta = {
            itemId: voce.itemId,
            rawItemId: voce.rawItemId || voce.itemId,
            titolo: voce.name || null,
            motivo,
            gravita,
            richiedeIntervento: gravita === 'errore'
        };
        if (voce.risoluzione?.chiaveSuggerita) {
            voceSospetta.chiaveSuggerita = voce.risoluzione.chiaveSuggerita;
        }
        if (Array.isArray(voce.risoluzione?.alternative) && voce.risoluzione.alternative.length > 0) {
            voceSospetta.alternative = voce.risoluzione.alternative;
        }
        if (eIgnorato) {
            voceSospetta.ignorato = true;
        }
        sospette.push(voceSospetta);
    }

    return sospette;
}

module.exports = {
    GRAVITA_MOTIVI,
    gravitaDiMotivo,
    normalizzaVoceLibreria,
    applicaOverrideLibreria,
    arricchisciConTipoIncoerente,
    rilevaTitoliAmbigui,
    calcolaRisoluzioniSospette
};
