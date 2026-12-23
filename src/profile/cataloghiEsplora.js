/**
 * src/profile/cataloghiEsplora.js
 *
 * Il lato server di Esplora (ticket 05) e dei Cataloghi attivi (ticket 06).
 *
 * Perché vive nel profilo: `profile.catalogs` è la verità dei cataloghi attivi del
 * profilo (ticket 01), e il profilo è il modulo che possiede quella verità. Il
 * manifest e il pool leggono lo stesso campo con `cataloghiDelProfilo`.
 *
 * Le modalità non esistono più: i cataloghi sono del PROFILO, e le leve (medium,
 * politica anime, kids) sono uscite di `derivaLeve(tipo)` (`src/profile/tipo.js`).
 *
 * Regole dei ticket che questo file possiede:
 * - «un catalogo compare solo dove è servibile» (ticket 05): un film non compare
 *   in un profilo Bambini; i gruppi vuoti spariscono dalla risposta, non tornano `[]`.
 * - le righe del grafo NON si ricalcolano qui: si chiedono allo stesso resolver
 *   che usa il manifest (`resolveProfileShelves` + `catalogDefinitionsFromShelves`).
 * - un id ignoto, un profilo ignoto o un ordine con id estranei/duplicati sono
 *   errori 400 dichiarati, mai un default silenzioso.
 * - ogni scrittura ricalcola l'impronta del manifest e alza `pendingStremioResync`
 *   quando cambia, ma solo se il profilo toccato è quello attivo: il manifest serve
 *   il profilo attivo, e modificare gli altri non cambia nulla di ciò che Stremio vede.
 */

const { nanoid } = require('nanoid');
const AddonConfig = require('../models/AddonConfig');
const {
    derivaLeve,
    tipoDiProfilo,
    conformeAlTipo
} = require('./tipo');
const { risolviProfiloAttivo } = require('./door');
const { buildManifestFingerprint } = require('../stremio/fingerprint');
const { WATCHLIST_CATALOGS } = require('../stremio/manifest');
const { catalogDefinitionsFromShelves, isHeroCatalogId } = require('../catalog/registry');
const { resolveCatalogDefinition } = require('../catalog/catalogDefinition');
const { getCatalogKind } = require('../catalog/catalogKind');
const { resolveProfileShelves } = require('../stremio/shelvesResolver');
const { servibileWatchlist, statoCataloghiProfilo } = require('./cataloghiDefault');

/** Ordine dei tipi dentro «Tutti» (ticket 05: intestazioni per tipo). */
const ORDINE_TIPI = Object.freeze(['film', 'serie', 'anime', 'bambini']);

function errore(codice, messaggio, status = 400) {
    const err = new Error(messaggio);
    err.status = status;
    err.code = codice;
    return err;
}

function mappaPreset() {
    const mappa = new Map();
    try {
        const { getPresets } = require('../catalog/presets');
        for (const preset of getPresets()) mappa.set(preset.id, preset);
    } catch (_err) {
        // Senza preset il resto della risposta resta valido (grafo, watchlist, creazioni).
    }
    return mappa;
}

function baseIdDi(id) {
    return typeof id === 'string' && id.startsWith('yaca_preset_') ? id.replace('yaca_preset_', '') : id;
}

/**
 * Marcatore «catalogo per bambini» disponibile oggi: la categoria del preset
 * (`👨‍👩‍👧‍👦 Bambini & Famiglia`) oppure un flag esplicito `kids`/`isKids`.
 * Le creazioni non hanno ancora un modo per dichiararlo: quindi non compaiono in
 * Bambini (ticket 05).
 */
function ePerBambini(definizione, presetMap) {
    if (!definizione) return false;
    if (definizione.kids === true || definizione.isKids === true) return true;
    const categoria = typeof definizione.category === 'string'
        ? definizione.category
        : (presetMap.get(baseIdDi(definizione.id))?.category || '');
    return /bambini/i.test(categoria);
}

/**
 * Il tipo mostrato accanto al catalogo (ticket 06: «badge film / serie / anime»).
 * Il gruppo «Bambini» di Esplora (ticket 05) è fatto dai cataloghi curati per
 * l'infanzia, che non sono un medium: quelli non-anime finiscono lì.
 */
function tipoDi(definizione, presetMap) {
    if (!definizione) return 'film';
    const kind = getCatalogKind(definizione);
    if (kind.anime === 'yes' || definizione.isAnime === true || definizione.anime === true) return 'anime';
    if (ePerBambini(definizione, presetMap)) return 'bambini';
    return Array.isArray(kind.mediaSet) && kind.mediaSet.includes('film') ? 'film' : 'serie';
}

/**
 * Un catalogo è servibile in un profilo? Le leve del tipo filtrano anime e medium
 * (`conformeAlTipo`); in Bambini serve in più la curatela.
 *
 * Grafo e watchlist sono già filtrati per contenuto al serving (il pool manda
 * `kids: true` al grafo, il catalogHandler applica `applyKidsMode`), quindi
 * restano servibili; un catalogo statico (preset/creazione) invece deve essere
 * dichiarato per l'infanzia, altrimenti è un lasciapassare che i ticket non concedono.
 */
function servibileNelProfilo(definizione, fonte, leve, presetMap) {
    if (!definizione) return false;
    if (!conformeAlTipo(definizione, leve)) return false;
    if (leve.medium) {
        const media = mediaDi(definizione);
        if ((media === 'movie' || media === 'series') && media !== leve.medium) return false;
    }
    if (!leve.kids) return true;
    if (fonte === 'grafo' || fonte === 'watchlist') return true;
    return ePerBambini(definizione, presetMap);
}

const WATCHLIST_PER_ID = new Map(WATCHLIST_CATALOGS.map(c => [c.id, c]));

/**
 * Il profilo bersaglio di una richiesta Esplora. Un `profileId` che non è fra quelli
 * dell'account è un 404 dichiarato: la proprietà si verifica, non si presume.
 *
 * @param {object} userConfig
 * @param {string|null} profileIdRichiesto
 * @returns {object}
 */
function profiloBersaglio(userConfig, profileIdRichiesto = null) {
    const profili = Array.isArray(userConfig?.profiles) ? userConfig.profiles : [];
    if (profileIdRichiesto !== null && profileIdRichiesto !== undefined && profileIdRichiesto !== '') {
        const trovato = profili.find(p => p && String(p.id) === String(profileIdRichiesto));
        if (!trovato) {
            throw errore('non_trovato', `Profilo non trovato: ${profileIdRichiesto}.`, 404);
        }
        return trovato;
    }
    const attivo = risolviProfiloAttivo({ userConfig });
    return profili.find(p => p && String(p.id) === String(attivo)) || profili[0] || null;
}

/**
 * Contesto di una richiesta Esplora: profilo, leve del tipo, scaffali del grafo
 * (resolver del manifest), preset e mappa degli attivi. Calcolato una volta per richiesta.
 *
 * @param {object} userConfig configurazione risolta (resolveUserConfig)
 * @param {string|null} profileIdRichiesto
 */
async function contestoEsplora(userConfig, profileIdRichiesto = null) {
    if (!userConfig) throw errore('non_trovato', 'Account utente non trovato.', 404);

    const profilo = profiloBersaglio(userConfig, profileIdRichiesto);
    if (!profilo) throw errore('non_trovato', 'Profilo non trovato.', 404);
    const profiloId = String(profilo.id);
    const tipo = tipoDiProfilo(profilo);
    const leve = derivaLeve(tipo);

    // Stesso resolver del manifest: nessuna seconda logica sugli scaffali. Per un profilo
    // non attivo si sposta solo la lente del resolver (`profileId`), non lo stato dell'account.
    const configPerProfilo = String(userConfig.activeProfileId || '') === profiloId
        ? userConfig
        : { ...userConfig, activeProfileId: profiloId };
    // Tetto di un secondo: se il grafo non risponde in tempo la lista si apre senza scaffali
    // dinamici (e senza dire «zero cataloghi»: i preset ci sono comunque). Il calcolo continua
    // dietro e popola la cache per l'apertura successiva.
    const shelves = await Promise.race([
        resolveProfileShelves({ userConfig: configPerProfilo, profileId: profiloId }).catch(() => []),
        new Promise((resolve) => setTimeout(() => resolve([]), 1000))
    ]);
    const definizioniGrafo = catalogDefinitionsFromShelves(shelves);
    const presetMap = mappaPreset();
    const stato = statoCataloghiProfilo({ profile: profilo, shelves, leve });
    const attive = new Map(stato.voci.map(v => [v.id, v.ordine]));

    return {
        userConfig,
        profilo,
        profiloId,
        tipo,
        leve,
        shelves,
        definizioniGrafo,
        presetMap,
        attive,
        voci: stato.voci,
        esplicito: stato.esplicito
    };
}

/**
 * Le voci attive effettive del profilo. Con `profile.catalogs` dichiarato sono quelle
 * (anche vuoto); con campo assente sono il seed di default, filtrato sugli elementi
 * davvero servibili nel profilo.
 */
function vociAttiveEffettive(contesto) {
    if (contesto.esplicito) return contesto.voci;
    return contesto.voci.filter(voce => {
        const trovato = trovaDefinizione(voce.id, contesto);
        return Boolean(trovato) && servibileNelProfilo(trovato.definizione, trovato.fonte, contesto.leve, contesto.presetMap);
    });
}

/**
 * Il medium effettivo di un catalogo, separato dal tipo mostrato.
 *
 * `tipo` risponde a «in che gruppo lo metto» (film / serie / anime / bambini),
 * ma `anime` e `bambini` non sono medium: una riga anime può essere fatta di
 * serie o di film. Senza questo campo l'interfaccia indovina «film» e sbaglia
 * icona, tipo dichiarato e anteprima.
 *
 * @returns {'movie'|'series'|null} null quando il catalogo contiene entrambi
 */
function mediaDi(definizione) {
    if (!definizione) return 'movie';
    if (definizione.type === 'movie' || definizione.type === 'series') return definizione.type;
    const kind = getCatalogKind(definizione);
    const mediaSet = Array.isArray(kind?.mediaSet) ? kind.mediaSet : [];
    const film = mediaSet.includes('film');
    const serie = mediaSet.includes('serie');
    if (film && !serie) return 'movie';
    if (serie && !film) return 'series';
    if (film && serie) return null;
    return definizione.isAnime === true ? null : 'movie';
}

function voceDi(definizione, fonte, contesto) {
    const id = String(definizione.id);
    const ordine = contesto.attive.has(id) ? contesto.attive.get(id) : null;
    const tipo = tipoDi(definizione, contesto.presetMap);
    const media = mediaDi(definizione);
    return {
        id,
        nome: definizione.name || definizione.nome || id,
        tipo,
        media,
        // Il tipo che il manifest dichiara a Stremio. Solo la WATCHLIST anime è dichiarata
        // `anime`; uno scaffale del grafo resta del suo medium, anche quando il badge dice
        // «anime». Derivare il tipo dal badge mandava l'interfaccia a chiedere
        // `catalog/anime/yaca_xxx_series`, che il manifest dichiara `series`: anteprima vuota
        // su uno scaffale che ha venti titoli.
        stremioType: (fonte === 'watchlist' && tipo === 'anime') ? 'anime' : (media || 'movie'),
        fonte,
        attivo: contesto.attive.has(id),
        ordine,
        // Perché esiste questo scaffale: solo per le righe del grafo, che sono quelle che
        // nascono da una decisione da spiegare.
        ...(fonte === 'grafo' ? {
            nomeFonte: definizione.nome_fonte || null,
            confidenza: definizione.confidenza ?? null,
            semiRappresentativi: Array.isArray(definizione.semi_rappresentativi) ? definizione.semi_rappresentativi : [],
            semiMembri: Array.isArray(definizione.semi_membri) ? definizione.semi_membri : []
        } : {})
    };
}

function confrontoTesto(a, b) {
    const x = String(a || '');
    const y = String(b || '');
    return x < y ? -1 : (x > y ? 1 : 0);
}

/**
 * Tutto ciò che Esplora disegna per il profilo, in una risposta.
 * I gruppi vuoti sono OMESSI (ticket 05: la riga non compare, non una riga vuota).
 *
 * @param {object} userConfig
 * @param {string|null} profileId
 * @returns {Promise<{profiloId: string, tipo: string, gruppi: object, configVersion: string|null}>}
 */
async function elencaEsplora(userConfig, profileId = null) {
    const contesto = await contestoEsplora(userConfig, profileId);
    const gruppi = {};

    const suggerimenti = contesto.definizioniGrafo
        .filter(def => servibileNelProfilo(def, 'grafo', contesto.leve, contesto.presetMap))
        .map(def => voceDi(def, 'grafo', contesto));
    if (suggerimenti.length > 0) gruppi.suggerimenti = suggerimenti;

    const watchlist = WATCHLIST_CATALOGS
        .filter(def => servibileWatchlist(def, contesto.leve))
        .map(def => voceDi(def, 'watchlist', contesto));
    if (watchlist.length > 0) gruppi.watchlist = watchlist;

    const creazioni = (Array.isArray(contesto.userConfig.customCatalogs) ? contesto.userConfig.customCatalogs : [])
        .filter(def => def && def.id && def.isActive !== false)
        .filter(def => servibileNelProfilo(def, 'creazione', contesto.leve, contesto.presetMap))
        .map(def => voceDi(def, 'creazione', contesto));
    if (creazioni.length > 0) gruppi.creazioni = creazioni;

    // «Tutti»: i preset servibili, raggruppabili per tipo. Ordine deterministico:
    // tipo (film, serie, anime, bambini) e poi nome.
    const tutti = [...contesto.presetMap.values()]
        .filter(def => servibileNelProfilo(def, 'preset', contesto.leve, contesto.presetMap))
        .map(def => voceDi(def, 'preset', contesto))
        .sort((a, b) => (ORDINE_TIPI.indexOf(a.tipo) - ORDINE_TIPI.indexOf(b.tipo)) || confrontoTesto(a.nome, b.nome));
    if (tutti.length > 0) gruppi.tutti = tutti;

    // Nessuno scarto silenzioso: un id attivo che non compare in nessun gruppo
    // (es. catalogo diventato incompatibile dopo un cambio di tipo) si dichiara.
    const elencati = new Set(Object.values(gruppi).flat().map(v => v.id));
    const orfani = [...contesto.attive.keys()].filter(id => !elencati.has(id));
    if (orfani.length > 0) {
        console.warn(`[Esplora] profilo ${contesto.profiloId} (${contesto.tipo}): ${orfani.length} cataloghi attivi non servibili/non elencati (${orfani.join(', ')})`);
    }

    return {
        profiloId: contesto.profiloId,
        tipo: contesto.tipo,
        gruppi,
        configVersion: contesto.userConfig?.configVersion || null
    };
}

/**
 * Risolve una definizione per id, fra watchlist, scaffali del grafo, preset e
 * creazioni. Restituisce anche la fonte, che decide la servibilità in Bambini.
 */
function trovaDefinizione(id, contesto) {
    if (WATCHLIST_PER_ID.has(id)) return { definizione: WATCHLIST_PER_ID.get(id), fonte: 'watchlist' };

    const daGrafo = contesto.definizioniGrafo.find(def => def.id === id);
    if (daGrafo) return { definizione: daGrafo, fonte: 'grafo' };

    const daCreazione = (Array.isArray(contesto.userConfig.customCatalogs) ? contesto.userConfig.customCatalogs : [])
        .find(def => def && def.id === id);
    if (daCreazione) return { definizione: daCreazione, fonte: 'creazione' };

    const dalPreset = contesto.presetMap.get(id) || contesto.presetMap.get(baseIdDi(id));
    if (dalPreset) return { definizione: dalPreset, fonte: 'preset' };

    // Ultima possibilità: il resolver canonico (profilo/custom/scaffali già in cache).
    const canonica = resolveCatalogDefinition(id, contesto.userConfig, baseIdDi(id));
    if (canonica) return { definizione: canonica, fonte: isHeroCatalogId(id) ? 'grafo' : 'creazione' };

    return null;
}

/**
 * Ricalcola impronta e versione e persiste i cataloghi di UN profilo.
 * Stessa catena dell'attivazione di un profilo (ticket 04): senza il nuovo
 * `configVersion` + `pendingStremioResync` il riconciliatore non spinge nulla.
 */
async function salvaCataloghi({ userConfig, contesto, voci }) {
    const uuid = userConfig?.addonUuid || null;
    if (!uuid) throw errore('non_trovato', 'Account utente non trovato.', 404);

    const catalogs = voci.map((voce, idx) => ({ id: voce.id, ordine: idx }));
    const profiloAggiornato = { ...contesto.profilo, catalogs };

    // Il manifest serve il profilo ATTIVO: modificare le liste di un altro profilo
    // non deve dichiarare una risincronizzazione che non cambierebbe nulla.
    const toccaManifest = contesto.profiloId === String(risolviProfiloAttivo({ userConfig }));
    if (!toccaManifest) {
        await AddonConfig.updateOne(
            { uuid, 'profiles.id': contesto.profiloId },
            { $set: { 'profiles.$.catalogs': catalogs } }
        );
        return {
            profiloId: contesto.profiloId,
            tipo: contesto.tipo,
            configVersion: userConfig?.configVersion || null,
            manifestChanged: false,
            cataloghi: catalogs,
            attivi: voci.map(v => v.id)
        };
    }

    const profiliDopo = (userConfig.profiles || []).map(p =>
        (p && String(p.id) === contesto.profiloId ? profiloAggiornato : p));
    const nextFingerprint = buildManifestFingerprint({
        activeProfileId: contesto.profiloId,
        profiles: profiliDopo,
        customCatalogs: userConfig?.customCatalogs || []
    });
    const previousFingerprint = typeof userConfig?.manifestFingerprint === 'string'
        ? userConfig.manifestFingerprint
        : null;
    const manifestChanged = !previousFingerprint || previousFingerprint !== nextFingerprint;
    const configVersion = manifestChanged
        ? nanoid(8)
        : (userConfig?.configVersion || nanoid(8));

    await AddonConfig.updateOne(
        { uuid, 'profiles.id': contesto.profiloId },
        {
            $set: {
                'profiles.$.catalogs': catalogs,
                'config.manifestFingerprint': nextFingerprint,
                'config.configVersion': configVersion,
                // «Invalidare» = il manifest va riscritto: senza questo il
                // riconciliatore all'avvio non spinge la nuova collezione.
                'config.pendingStremioResync': true
            }
        }
    );

    return {
        profiloId: contesto.profiloId,
        tipo: contesto.tipo,
        configVersion,
        manifestChanged,
        cataloghi: catalogs,
        attivi: voci.map(v => v.id)
    };
}

/**
 * Attiva o disattiva un catalogo nel profilo. Idempotente: un doppio click non
 * riscrive niente e non bumpa la versione.
 */
async function attivaCatalogo({ userConfig, id, attivo, profileId = null } = {}) {
    if (typeof id !== 'string' || !id.trim()) {
        throw errore('catalogo_non_valido', 'Il campo `id` è obbligatorio e deve essere una stringa non vuota.');
    }
    if (typeof attivo !== 'boolean') {
        throw errore('catalogo_non_valido', 'Il campo `attivo` è obbligatorio e deve essere booleano (true/false).');
    }

    const contesto = await contestoEsplora(userConfig, profileId);
    const trovato = trovaDefinizione(id.trim(), contesto);
    if (!trovato) {
        throw errore('catalogo_non_valido', `Catalogo sconosciuto: ${id}. Non esiste fra grafo, watchlist, preset e creazioni.`);
    }
    if (!servibileNelProfilo(trovato.definizione, trovato.fonte, contesto.leve, contesto.presetMap)) {
        throw errore('catalogo_non_servibile', `Il catalogo ${id} non è servibile nel profilo ${contesto.tipo}.`);
    }

    const attive = vociAttiveEffettive(contesto);
    const presente = attive.some(voce => voce.id === id.trim());
    let voci = attive;
    if (attivo && !presente) {
        // In coda, con l'ordine progressivo: l'ultimo attivato sta in fondo.
        voci = [...attive, { id: id.trim(), ordine: attive.length }];
    } else if (!attivo && presente) {
        voci = attive.filter(voce => voce.id !== id.trim());
    }

    const invariato = voci.length === attive.length
        && voci.every((voce, idx) => voce.id === attive[idx].id);
    if (invariato) {
        return {
            profiloId: contesto.profiloId,
            tipo: contesto.tipo,
            id: id.trim(),
            attivo: presente,
            attivi: voci.map(v => v.id),
            configVersion: userConfig?.configVersion || null,
            manifestChanged: false
        };
    }

    return {
        ...(await salvaCataloghi({ userConfig, contesto, voci })),
        id: id.trim(),
        attivo
    };
}

/**
 * Riscrive l'ordine dei cataloghi attivi del profilo. Gli id estranei, i
 * duplicati e gli attivi mancanti sono rifiutati: un riordino non è un modo per
 * disattivare qualcosa di nascosto.
 */
async function riordinaCataloghi({ userConfig, ids, profileId = null } = {}) {
    if (!Array.isArray(ids)) {
        throw errore('ordine_non_valido', 'Il campo `ids` è obbligatorio e deve essere un array di identificatori.');
    }
    if (ids.some(id => typeof id !== 'string' || !id.trim())) {
        throw errore('ordine_non_valido', 'Ogni elemento di `ids` deve essere una stringa non vuota.');
    }
    if (new Set(ids).size !== ids.length) {
        throw errore('ordine_duplicato', '`ids` contiene duplicati: un catalogo può comparire una sola volta.');
    }

    const contesto = await contestoEsplora(userConfig, profileId);
    const attive = vociAttiveEffettive(contesto);
    const idAttivi = attive.map(voce => voce.id);

    const estranei = ids.filter(id => !idAttivi.includes(id));
    if (estranei.length > 0) {
        throw errore('catalogo_non_attivo', `Non sono attivi nel profilo ${contesto.tipo}: ${estranei.join(', ')}.`);
    }
    const mancanti = idAttivi.filter(id => !ids.includes(id));
    if (mancanti.length > 0) {
        throw errore('ordine_incompleto', `Mancano dall'ordine cataloghi attivi: ${mancanti.join(', ')}.`);
    }

    const invariato = ids.every((id, idx) => id === idAttivi[idx]);
    if (invariato) {
        return {
            profiloId: contesto.profiloId,
            tipo: contesto.tipo,
            attivi: idAttivi,
            configVersion: userConfig?.configVersion || null,
            manifestChanged: false
        };
    }

    return salvaCataloghi({
        userConfig,
        contesto,
        voci: ids.map(id => ({ id }))
    });
}

module.exports = {
    ORDINE_TIPI,
    profiloBersaglio,
    tipoDi,
    mediaDi,
    ePerBambini,
    servibileNelProfilo,
    servibileWatchlist,
    elencaEsplora,
    attivaCatalogo,
    riordinaCataloghi
};
