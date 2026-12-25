/**
 * src/stremio/snapshotStremio.js
 *
 * Snapshots locali dell'account Stremio (handoff v6, guardrail 5): prima di ogni scrittura
 * verso Stremio si salva lo stato precedente con data e causa; il ripristino rilegge da qui.
 *
 * Il documento conserva `dati` grezzi (possono contenere `transportUrl` con token): verso
 * l'agente si espone solo il `riepilogo`, mai `dati`. Il modello si tocca solo da questo file.
 */
const { nanoid } = require('nanoid');
const StremioSnapshot = require('../models/StremioSnapshot');

// Quanti snapshot tenere per (owner, tipo, scope): i più vecchi si buttano.
const SNAPSHOT_MAX = 30;

async function creaSnapshot({ owner, tipo, scope = null, causa = null, riepilogo = null, dati = null }) {
    if (!owner) throw new Error('creaSnapshot: owner obbligatorio');
    const doc = {
        id: `snap_${nanoid(10)}`,
        owner: String(owner),
        tipo,
        scope: scope === null || scope === undefined ? null : String(scope),
        causa: causa ? String(causa).slice(0, 120) : null,
        creatoIl: new Date(),
        riepilogo,
        dati
    };
    const materializzato = await StremioSnapshot.create(doc);
    if (typeof StremioSnapshot.find === 'function') {
        // Potatura best-effort: non deve mai far fallire la scrittura Stremio.
        Promise.resolve()
            .then(async () => {
                const vecchi = await StremioSnapshot.find({ owner: doc.owner, tipo, scope: doc.scope })
                    .sort({ creatoIl: -1 })
                    .skip(SNAPSHOT_MAX)
                    .select({ id: 1 })
                    .lean();
                const ids = (vecchi || []).map(v => v.id).filter(Boolean);
                if (ids.length > 0 && typeof StremioSnapshot.deleteMany === 'function') {
                    await StremioSnapshot.deleteMany({ owner: doc.owner, id: { $in: ids } });
                }
            })
            .catch(() => {});
    }
    return formaSanificata(materializzato || doc);
}

function formaSanificata(doc) {
    if (!doc) return null;
    return {
        id: doc.id,
        tipo: doc.tipo,
        scope: doc.scope ?? null,
        causa: doc.causa ?? null,
        creatoIl: doc.creatoIl instanceof Date ? doc.creatoIl.toISOString() : (doc.creatoIl || null),
        riepilogo: doc.riepilogo ?? null
    };
}

async function elencaSnapshot({ owner, tipo = null, scope = null, limit = 20 } = {}) {
    if (!owner) return [];
    const filtro = { owner: String(owner) };
    if (tipo) filtro.tipo = tipo;
    if (scope !== null && scope !== undefined) filtro.scope = String(scope);
    const query = StremioSnapshot.find(filtro).sort({ creatoIl: -1 }).limit(Math.min(Math.max(Number(limit) || 20, 1), 50));
    const docs = typeof query.lean === 'function' ? await query.lean() : await query;
    return (docs || []).map(formaSanificata);
}

/** Legge lo snapshot completo (incluso `dati`): solo per il ripristino, mai per le risposte. */
async function leggiSnapshot({ owner, id }) {
    if (!owner || !id) return null;
    const query = StremioSnapshot.findOne({ owner: String(owner), id: String(id) });
    const doc = query && typeof query.lean === 'function' ? await query.lean() : await query;
    return doc || null;
}

module.exports = {
    SNAPSHOT_MAX,
    creaSnapshot,
    elencaSnapshot,
    leggiSnapshot,
    formaSanificata
};
