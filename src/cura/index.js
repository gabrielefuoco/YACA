/**
 * src/cura/index.js
 *
 * LA PORTA DEL MODULO CURA (ticket 13–15, 21).
 *
 * Perché una porta sola: le rotte `/api/agent/v1` e i test parlano solo con queste
 * funzioni, mai con i modelli Mongo (`models/Cura`, `models/HomeCompilata`). Dentro il
 * modulo stanno anche i limiti dichiarati (un posto solo, `limiti.js`), la risoluzione
 * delle operazioni in gruppi dichiarati e la compilazione sincrona.
 *
 * **Niente istantanee di profilo (handoff v7)**: la home è un documento unico per profilo,
 * sovrascritto a ogni compilazione; nessuno storico e nessun rollback.
 */
const { LIMITI } = require('./limiti');
const { OPERAZIONI_AMMESSE } = require('./operazioni');
const { ErroreCura } = require('./errori');
const { leggiCura, leggiStoricoCura, scriviCura, patchCura } = require('./cura');
const { compila } = require('./compila');
const { leggiStato, leggiSemi, leggiRighe, leggiDettagliSemi, leggiMetaSemiBatch, svuotaCacheMetaSemi } = require('./letture');

/**
 * La home corrente di un profilo, per chi la home la serve (ticket 16–17).
 *
 * Perché una funzione sulla porta e non un accesso diretto al modello: pool, manifest
 * e catalog handler conoscono solo questa porta. Restituisce `null` quando non esiste
 * (mai compilata, o svuotata): il chiamante resta sulla home automatica di oggi.
 * Le righe escono già ordinate per `ordine`, senza campi interni della risoluzione.
 *
 * @param {{userId?: string, profileId?: string}} params
 * @returns {Promise<{compilataIl: Date, versioni: object, righe: Array<object>}|null>}
 */
async function homeCorrente({ userId = null, profileId = null } = {}) {
    if (!userId || !profileId) return null;
    const HomeCompilata = require('./models/HomeCompilata');
    const doc = await HomeCompilata.findOne({
        owner: String(userId),
        profilo: String(profileId)
    }).lean();
    if (!doc || !doc.compilataIl || !Array.isArray(doc.righe)) return null;
    const righe = doc.righe
        .filter(r => r && typeof r === 'object')
        .map((r, idx) => ({ r, idx }))
        .sort((a, b) => {
            const oa = Number(a.r.ordine);
            const ob = Number(b.r.ordine);
            return ((Number.isFinite(oa) ? oa : Infinity) - (Number.isFinite(ob) ? ob : Infinity)) || (a.idx - b.idx);
        })
        .map(({ r }) => ({
            rowId: r.rowId,
            catalog_id: r.catalog_id || null,
            nome: r.nome || '',
            ordine: Number(r.ordine) || 0,
            origine: r.origine || 'motore',
            stato: r.stato === 'spenta' ? 'spenta' : 'accesa',
            ...(r.nascosta ? { nascosta: true } : {}),
            medium: r.medium === 'series' || r.medium === 'tv' ? 'series' : 'movie',
            semi: Array.isArray(r.semi) ? r.semi : [],
            titoli: Array.isArray(r.titoli) ? r.titoli : []
        }));
    return {
        compilataIl: doc.compilataIl || null,
        versioni: doc.versioni || {},
        righe
    };
}

module.exports = {
    LIMITI,
    OPERAZIONI_AMMESSE,
    ErroreCura,
    leggiCura,
    leggiStoricoCura,
    scriviCura,
    patchCura,
    compila,
    homeCorrente,
    leggiStato,
    leggiSemi,
    leggiRighe,
    leggiDettagliSemi,
    leggiMetaSemiBatch,
    svuotaCacheMetaSemi
};
