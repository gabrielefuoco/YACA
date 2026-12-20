/**
 * src/profile/cataloghiDefault.js
 *
 * La regola «assente = seed di default, array vuoto = niente attivo» per
 * `config.cataloghi[modo]`, in un posto solo.
 *
 * Il manifest e Esplora leggono la stessa lista effettiva: se la chiave della
 * modalità è assente, il default comprende watchlist applicabili (in testa),
 * scaffali correnti del grafo (ordine slot) e cataloghi legacy del profilo /
 * selectedPresets mappabili su un preset canonico. La lista NON viene scritta
 * qui: la materializza il primo toggle (`attivaCatalogo`) o il salvataggio
 * dell'ordine (`riordinaCataloghi`).
 */

const { getCatalogKind } = require('../catalog/catalogKind');
const {
    normalizzaModo,
    cataloghiModoDichiarati,
    cataloghiDelModo
} = require('./modo');

/**
 * Le watchlist seguono il medium e l'asse anime della modalità.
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

function _indicePreset() {
    try {
        const { getPresets } = require('../catalog/presets');
        const mappa = new Map();
        for (const preset of getPresets()) {
            if (!preset || !preset.id) continue;
            mappa.set(preset.id, preset);
            mappa.set(`yaca_preset_${preset.id}`, preset);
        }
        return mappa;
    } catch (_err) {
        return new Map();
    }
}

function _presetCanonico(valore, indice) {
    if (typeof valore !== 'string') return null;
    const v = valore.trim();
    if (!v) return null;
    const senzaPrefisso = v.replace(/^yaca_preset_/, '');
    for (const candidato of [v, `yaca_preset_${senzaPrefisso}`, senzaPrefisso, `preset_${senzaPrefisso}`]) {
        const trovato = indice.get(candidato);
        if (trovato) return trovato.id;
    }
    return null;
}

function _profiloDellaModalita(userConfig, modo) {
    const profili = Array.isArray(userConfig?.profiles) ? userConfig.profiles : [];
    const cercato = normalizzaModo(modo);
    return profili.find(p => p && normalizzaModo(p.modo) === cercato)
        || profili.find(p => p && String(p.id) === String(userConfig?.activeProfileId))
        || profili[0]
        || null;
}

/**
 * Seed dei cataloghi di una modalità quando `config.cataloghi[modo]` è assente.
 * Ordine: watchlist applicabili, scaffali correnti del grafo per slot, cataloghi
 * legacy del profilo (preset canonicalizzati / creazioni salvate), quindi
 * `selectedPresets` mappabili.
 *
 * @returns {string[]} id unici nell'ordine di seed
 */
function cataloghiDefaultDelModo({
    userConfig = {},
    modo = null,
    profile = null,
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
    scaffali.sort((a, b) => (Number(a?.slot ?? 0) - Number(b?.slot ?? 0)));
    for (const shelf of scaffali) push(shelf?.catalog_id || shelf?.id);

    const profilo = profile || _profiloDellaModalita(userConfig, modo);
    const indicePreset = _indicePreset();

    const daCatalogsProfilo = Array.isArray(profilo?.catalogs)
        ? profilo.catalogs.filter(c => c && c.isActive !== false && c.id)
        : [];
    if (daCatalogsProfilo.length > 0) {
        for (const catalogo of daCatalogsProfilo) {
            const id = typeof catalogo.id === 'string' ? catalogo.id.trim() : '';
            push(_presetCanonico(catalogo.id, indicePreset) || id);
        }
        return ids;
    }

    const rawSelected = profilo?.uiState?.selectedPresets ?? profilo?.raw_ui_state?.selectedPresets;
    if (Array.isArray(rawSelected)) {
        for (const voce of rawSelected) {
            const canonico = _presetCanonico(voce, indicePreset);
            if (canonico) push(canonico);
        }
    }

    return ids;
}

/**
 * Stato effettivo dei cataloghi di una modalità:
 * - `esplicito: true` quando `config.cataloghi[modo]` esiste (anche vuoto);
 * - `esplicito: false` quando è assente: le voci sono il seed di default.
 *
 * @returns {{esplicito: boolean, voci: Array<{id: string, ordine: number}>}}
 */
function statoCataloghiModo({
    userConfig = {},
    modo = null,
    profile = null,
    shelves = [],
    leve = null
} = {}) {
    const dichiarati = cataloghiModoDichiarati(userConfig, modo);
    if (dichiarati !== null) {
        return { esplicito: true, voci: cataloghiDelModo(userConfig, modo) };
    }
    const ids = cataloghiDefaultDelModo({ userConfig, modo, profile, shelves, leve });
    return {
        esplicito: false,
        voci: ids.map((id, ordine) => ({ id, ordine }))
    };
}

module.exports = {
    servibileWatchlist,
    cataloghiDefaultDelModo,
    statoCataloghiModo,
    _profiloDellaModalita
};
