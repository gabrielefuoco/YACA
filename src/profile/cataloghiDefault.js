/**
 * src/profile/cataloghiDefault.js
 *
 * La regola «assente = seed di default, array vuoto = niente attivo» per i cataloghi
 * attivi del PROFILO (`profile.catalogs`, ticket 01), in un posto solo.
 *
 * Il manifest e Esplora leggono la stessa lista effettiva: se `profile.catalogs` è
 * assente, il default comprende watchlist applicabili (in testa) e scaffali correnti
 * del grafo (ordine slot). La lista NON viene scritta qui: la materializza il primo
 * toggle (`attivaCatalogo`) o il salvataggio dell'ordine (`riordinaCataloghi`).
 *
 * Perché sul profilo: i cataloghi attivi sono di chi guarda, non dell'account — due
 * profili dello stesso account non devono scambiarsi le righe.
 */

const { getCatalogKind } = require('../catalog/catalogKind');

/**
 * Le watchlist seguono l'asse anime delle leve del profilo.
 * Stessa regola di Esplora: in Bambini restano tutte (i titoli si filtrano a valle).
 */
function servibileWatchlist(definizione, leve) {
    if (!definizione) return false;
    const kind = getCatalogKind(definizione);
    const anime = Array.isArray(kind?.mediaSet) && kind.anime === 'yes';

    if (!leve) return true;
    if (leve.anime === 'only') return anime;
    if (leve.anime === 'exclude' && anime) return false;
    if (!leve.medium) return true;

    const voluto = leve.medium === 'movie' ? 'film' : 'serie';
    return Array.isArray(kind?.mediaSet) && kind.mediaSet.includes(voluto);
}

/**
 * I cataloghi attivi dichiarati dal profilo: `null` quando il campo è ASSENTE
 * (default non ancora materializzato), array (anche vuoto) quando è presente.
 *
 * L'assenza e la lista vuota hanno significati diversi: assente = seed di default,
 * vuoto = l'utente ha spento tutto.
 *
 * @param {object|null} profilo
 * @returns {Array|null}
 */
function cataloghiProfiloDichiarati(profilo) {
    if (!profilo || !Array.isArray(profilo.catalogs)) return null;
    return profilo.catalogs;
}

/**
 * I cataloghi attivi del profilo, nell'ordine dichiarato (`ordine`).
 *
 * Il sort è totale: a parità di `ordine` decide l'indice originale, così due letture
 * identiche danno lo stesso elenco (l'impronta del manifest è deterministica per
 * costruzione).
 *
 * @param {object|null} profilo
 * @returns {Array<{id: string, ordine: number}>}
 */
function cataloghiDelProfilo(profilo) {
    const lista = Array.isArray(profilo?.catalogs) ? profilo.catalogs : [];

    return lista
        .map((voce, idx) => {
            const id = voce && voce.id !== undefined && voce.id !== null ? String(voce.id) : '';
            if (!id) return null;
            const ordine = Number(voce.ordine);
            return { id, ordine: Number.isFinite(ordine) ? ordine : idx, _idx: idx };
        })
        .filter(Boolean)
        .sort((a, b) => (a.ordine - b.ordine) || (a._idx - b._idx))
        .map(({ id, ordine }) => ({ id, ordine }));
}

/**
 * Seed dei cataloghi di un profilo quando `profile.catalogs` è assente.
 * Ordine: watchlist applicabili, scaffali correnti del grafo per slot.
 *
 * @returns {string[]} id unici nell'ordine di seed
 */
function cataloghiDefaultDelProfilo({
    shelves = [],
    leve = null
} = {}) {
    const ids = [];
    const visti = new Set();
    const push = (id) => {
        if (typeof id !== 'string') return;
        const pulito = id.trim();
        if (!pulito || visti.has(pulito)) return;
        visti.add(pulito);
        ids.push(pulito);
    };

    const { WATCHLIST_CATALOGS } = require('../stremio/manifest');
    for (const w of WATCHLIST_CATALOGS) {
        if (servibileWatchlist(w, leve)) push(w.id);
    }

    const scaffali = Array.isArray(shelves) ? [...shelves] : [];
    // Stessa regola del manifest: spenta o senza titoli non entra nel seed. I riassunti
    // del pool non hanno `titoli`, quindi il controllo tocca solo le righe grezze.
    const dichiarabili = scaffali
        .filter(s => s && s.stato !== 'spenta')
        .filter(s => !(Array.isArray(s.titoli) && s.titoli.length === 0));
    dichiarabili.sort((a, b) => (Number(a?.slot ?? a?.ordine ?? 0) - Number(b?.slot ?? b?.ordine ?? 0)));
    for (const shelf of dichiarabili) push(shelf?.catalog_id || shelf?.id);

    return ids;
}

/**
 * Stato effettivo dei cataloghi di un profilo:
 * - `esplicito: true` quando `profile.catalogs` esiste (anche vuoto);
 * - `esplicito: false` quando è assente: le voci sono il seed di default.
 *
 * @returns {{esplicito: boolean, voci: Array<{id: string, ordine: number}>}}
 */
function statoCataloghiProfilo({
    profile = null,
    shelves = [],
    leve = null
} = {}) {
    const dichiarati = cataloghiProfiloDichiarati(profile);
    if (dichiarati !== null) {
        return { esplicito: true, voci: cataloghiDelProfilo(profile) };
    }
    const ids = cataloghiDefaultDelProfilo({ shelves, leve });
    return {
        esplicito: false,
        voci: ids.map((id, ordine) => ({ id, ordine }))
    };
}

module.exports = {
    servibileWatchlist,
    cataloghiProfiloDichiarati,
    cataloghiDelProfilo,
    cataloghiDefaultDelProfilo,
    statoCataloghiProfilo
};
