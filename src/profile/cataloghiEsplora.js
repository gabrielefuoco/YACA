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
const { WATCHLIST_CATALOGS, CATALOGHI_FISSI } = require('../stremio/manifest');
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
 * Le voci attive effettive del profilo, filtrate su ciò che è davvero servibile.
 * Vale sia per la lista dichiarata (possono esserci id rimasti incompatibili dopo un
 * cambio di tipo) sia per il seed di default: una sola regola, così `attivi` e
 * `cataloghi?soloAttivi=1` dicono sempre la stessa cosa (handoff v8 §1).
 */
function vociAttiveEffettive(contesto) {
    return contesto.voci.filter(voce => {
        const trovato = trovaDefinizione(voce.id, contesto);
        return Boolean(trovato) && servibileNelProfilo(trovato.definizione, trovato.fonte, contesto.leve, contesto.presetMap);
    });
}

/** Id attivi servibili, nell'ordine dichiarato. */
function attiviDaVoci(voci, contesto) {
    const base = Array.isArray(voci)
        ? voci.filter(voce => {
            const trovato = trovaDefinizione(voce.id, contesto);
            return Boolean(trovato) && servibileNelProfilo(trovato.definizione, trovato.fonte, contesto.leve, contesto.presetMap);
        })
        : vociAttiveEffettive(contesto);
    return base.map(v => v.id);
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
        ...(definizione.descrizione ? { descrizione: String(definizione.descrizione) } : {}),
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
async function elencaEsplora(userConfig, profileId = null, opzioni = {}) {
    const contesto = await contestoEsplora(userConfig, profileId);
    const soloAttivi = opzioni && opzioni.soloAttivi === true;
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

    // Nessuno scarto silenzioso (handoff v8 §1): ogni id attivo non risolvibile o non
    // servibile è dichiarato in `orfani` con il motivo; i cataloghi fissi del manifest
    // (Ricerca) sono dichiarati in `fissi` così il conteggio combacia con Stremio.
    const orfani = [];
    for (const voce of contesto.voci) {
        const trovato = trovaDefinizione(voce.id, contesto);
        if (!trovato) {
            orfani.push({ id: voce.id, motivo: 'non-risolto' });
        } else if (!servibileNelProfilo(trovato.definizione, trovato.fonte, contesto.leve, contesto.presetMap)) {
            orfani.push({ id: voce.id, motivo: 'non-servibile' });
        }
    }
    if (orfani.length > 0) {
        console.warn(`[Esplora] profilo ${contesto.profiloId} (${contesto.tipo}): ${orfani.length} cataloghi attivi non servibili/non elencati (${orfani.map(o => o.id).join(', ')})`);
    }

    const attivi = attiviDaVoci(null, contesto);
    let gruppiRisposta = gruppi;
    if (soloAttivi) {
        gruppiRisposta = {};
        for (const [nome, voci] of Object.entries(gruppi)) {
            const filtrate = voci.filter(v => v.attivo === true);
            if (filtrate.length > 0) gruppiRisposta[nome] = filtrate;
        }
    }

    return {
        profiloId: contesto.profiloId,
        tipo: contesto.tipo,
        gruppi: gruppiRisposta,
        attivi,
        orfani,
        fissi: CATALOGHI_FISSI.map(f => ({ id: f.id, type: f.type, nome: f.nome })),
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
async function salvaCataloghi({ userConfig, contesto, voci, origine = 'pannello', cambi = null }) {
    const uuid = userConfig?.addonUuid || null;
    if (!uuid) throw errore('non_trovato', 'Account utente non trovato.', 404);

    const catalogs = voci.map((voce, idx) => ({ id: voce.id, ordine: idx }));
    const profiloAggiornato = { ...contesto.profilo, catalogs };
    const vociPrima = vociAttiveEffettive(contesto).map(v => ({ id: v.id }));
    const cambiEffettivi = Array.isArray(cambi) ? cambi : calcolaCambiCataloghi(vociPrima.map(v => v.id), voci.map(v => v.id));

    // Il manifest serve il profilo ATTIVO: modificare le liste di un altro profilo
    // non deve dichiarare una risincronizzazione che non cambierebbe nulla.
    const toccaManifest = contesto.profiloId === String(risolviProfiloAttivo({ userConfig }));
    const voceStorico = {
        il: new Date(),
        configVersion: userConfig?.configVersion || null,
        origine: origine === 'agente' ? 'agente' : 'pannello',
        profilo: contesto.profiloId,
        cambi: Array.isArray(cambiEffettivi) ? cambiEffettivi : []
    };
    // Traccia esplicita degli id spenti dall'utente: solo cosi` la riconciliazione distingue
    // «riga nuova mai vista» da «catalogo spento a mano».
    const aggiornaDisattivati = {};
    for (const c of (Array.isArray(cambiEffettivi) ? cambiEffettivi : [])) {
        if (!c || c.id === '_ordine' || typeof c.id !== 'string') continue;
        if (c.a === false) (aggiornaDisattivati.$addToSet = aggiornaDisattivati.$addToSet || { cataloghiDisattivati: [] }).cataloghiDisattivati.push(c.id);
        if (c.a === true) (aggiornaDisattivati.$pull = aggiornaDisattivati.$pull || { cataloghiDisattivati: c.id });
    }

    if (!toccaManifest) {
        await AddonConfig.updateOne(
            { uuid, 'profiles.id': contesto.profiloId },
            {
                $set: { 'profiles.$.catalogs': catalogs },
                $push: { cataloghiStorico: { $each: [voceStorico], $slice: -50 } },
                ...(aggiornaDisattivati.$addToSet ? { $addToSet: aggiornaDisattivati.$addToSet } : {}),
                ...(aggiornaDisattivati.$pull ? { $pull: aggiornaDisattivati.$pull } : {})
            }
        );
        return {
            profiloId: contesto.profiloId,
            tipo: contesto.tipo,
            configVersion: userConfig?.configVersion || null,
            manifestChanged: false,
            cataloghi: catalogs,
            attivi: attiviDaVoci(voci, contesto)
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

    voceStorico.configVersion = configVersion;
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
            },
            $push: { cataloghiStorico: { $each: [voceStorico], $slice: -50 } },
            ...(aggiornaDisattivati.$addToSet ? { $addToSet: aggiornaDisattivati.$addToSet } : {}),
            ...(aggiornaDisattivati.$pull ? { $pull: aggiornaDisattivati.$pull } : {})
        }
    );

    return {
        profiloId: contesto.profiloId,
        tipo: contesto.tipo,
        configVersion,
        manifestChanged,
        cataloghi: catalogs,
        attivi: attiviDaVoci(voci, contesto)
    };
}

/** Differenza fra la lista attiva prima e dopo: [{ id, da: boolean, a: boolean }]. */
function calcolaCambiCataloghi(prima = [], dopo = []) {
    const setPrima = new Set(prima);
    const setDopo = new Set(dopo);
    const cambi = [];
    for (const id of setDopo) {
        if (!setPrima.has(id)) cambi.push({ id, da: false, a: true });
    }
    for (const id of setPrima) {
        if (!setDopo.has(id)) cambi.push({ id, da: true, a: false });
    }
    if (cambi.length === 0 && prima.length > 0 && prima.join('|') !== dopo.join('|')) {
        cambi.push({ id: '_ordine', da: prima, a: dopo });
    }
    return cambi;
}

/**
 * Attiva o disattiva un catalogo nel profilo. Idempotente: un doppio click non
 * riscrive niente e non bumpa la versione.
 */
async function attivaCatalogo({ userConfig, id, attivo, profileId = null, origine = 'pannello' } = {}) {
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
            attivi: attiviDaVoci(voci, contesto),
            configVersion: userConfig?.configVersion || null,
            manifestChanged: false
        };
    }

    return {
        ...(await salvaCataloghi({
            userConfig,
            contesto,
            voci,
            origine,
            cambi: [{ id: id.trim(), da: presente, a: attivo === true }]
        })),
        id: id.trim(),
        attivo
    };
}

/**
 * Riscrive l'ordine dei cataloghi attivi del profilo. Gli id estranei, i
 * duplicati e gli attivi mancanti sono rifiutati: un riordino non è un modo per
 * disattivare qualcosa di nascosto.
 */
async function riordinaCataloghi({ userConfig, ids, profileId = null, origine = 'pannello' } = {}) {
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
        voci: ids.map(id => ({ id })),
        origine,
        cambi: [{ id: '_ordine', da: idAttivi, a: ids }]
    });
}

const RE_RIGA_DINAMICA = /^yaca_(r_)?[A-Za-z0-9-]+_(movie|series|tv)$/i;

function eIdRigaDinamica(id, customIds = new Set()) {
    if (typeof id !== 'string') return false;
    if (WATCHLIST_PER_ID.has(id)) return false;
    if (id.startsWith('yaca_preset_') || id === 'yaca_search_standard') return false;
    if (customIds.has(id)) return false;
    return RE_RIGA_DINAMICA.test(id);
}

function rigaServibile(riga) {
    if (!riga || typeof riga !== 'object') return false;
    if (riga.stato === 'spenta' || riga.nascosta === true) return false;
    if (Array.isArray(riga.titoli) && riga.titoli.length === 0) return false;
    return true;
}

/**
 * Riconciliazione dei cataloghi dinamici del profilo alla compilazione (handoff v8 §1).
 *
 * `profile.catalogs` dichiarato può contenere id di righe che non esistono più (orfani) e non
 * contenere righe nuove: qui si tolgono i `yaca_r_*`/`yaca_*` non più validi, si aggiungono
 * le righe nuove accese (non quelle spente/nascoste) e si preservano ordine, preset,
 * watchlist e creazioni scelte. Una riga che esisteva già e non era attiva era stata spenta
 * dall'utente: non si riattiva. Se `profile.catalogs` è assente (seed di default) non si
 * tocca nulla: il default segue già le righe correnti.
 */
async function riconciliaCataloghiProfilo({ userId = null, addonUuid = null, profiloId, righePrima = [], righeDopo = [], dryRun = false } = {}) {
    if (!profiloId) return { cambiato: false };
    let uuid = addonUuid;
    if (!uuid && userId) {
        try {
            const { accountDi } = require('../configurazione');
            const account = await accountDi(userId);
            uuid = account?.addonUuid || null;
        } catch (_err) { uuid = null; }
    }
    if (!uuid) return { cambiato: false };

    const doc = await AddonConfig.findOne({ uuid }).lean();
    if (!doc) return { cambiato: false };
    const profili = Array.isArray(doc.profiles) ? doc.profiles : [];
    const profilo = profili.find(p => p && String(p.id) === String(profiloId));
    if (!profilo || !Array.isArray(profilo.catalogs)) return { cambiato: false, motivo: 'nessuna-lista-esplicita' };

    const customIds = new Set((Array.isArray(doc.customCatalogs) ? doc.customCatalogs : []).map(c => c && c.id).filter(Boolean));
    const primaVoci = profilo.catalogs
        .map((v, idx) => ({ id: typeof v?.id === 'string' ? v.id : '', ordine: Number.isFinite(Number(v?.ordine)) ? Number(v.ordine) : idx, idx }))
        .filter(v => v.id)
        .sort((a, b) => (a.ordine - b.ordine) || (a.idx - b.idx))
        .map(v => v.id);
    const primaIdSet = new Set(primaVoci);

    const ereditati = Array.isArray(doc.cataloghiDisattivati) ? doc.cataloghiDisattivati.map(String) : [];
    // Lista stantia con id riga orfani (bug dei compile precedenti): si ripara da sola
    // riattivando le righe correnti, salvo quelle spente esplicitamente dall'utente.
    const customIdsSet = customIds;
    const spenteDallUtente = new Set(ereditati);
    const validi = (Array.isArray(righeDopo) ? righeDopo : []).filter(rigaServibile).map(r => String(r?.catalog_id || '')).filter(Boolean);
    const validiSet = new Set(validi);

    const rimossi = [];
    const tenute = [];
    for (const id of primaVoci) {
        if (eIdRigaDinamica(id, customIds) && !validiSet.has(id)) {
            rimossi.push(id);
            continue;
        }
        tenute.push(id);
    }
    // Si aggiungono le righe correnti non ancora attive, tranne quelle spente esplicitamente
    // dall'utente (`cataloghiDisattivati`).
    const aggiunti = [];
    for (const id of validi) {
        if (tenute.includes(id) || spenteDallUtente.has(id)) continue;
        tenute.push(id);
        aggiunti.push(id);
    }
    void customIdsSet;

    const dopoVoci = tenute;
    if (dopoVoci.length === primaVoci.length && dopoVoci.every((id, i) => id === primaVoci[i])) {
        return { cambiato: false };
    }

    const catalogs = dopoVoci.map((id, idx) => ({ id, ordine: idx }));
    const profiliDopo = profili.map(p => (p && String(p.id) === String(profiloId) ? { ...p, catalogs } : p));
    const attivo = String(doc.config?.activeProfileId || '');
    const toccaManifest = String(profiloId) === attivo;
    const cambi = calcolaCambiCataloghi(primaVoci, dopoVoci);
    const voceStorico = {
        il: new Date(),
        configVersion: doc.config?.configVersion || null,
        origine: 'compilazione',
        profilo: String(profiloId),
        cambi
    };

    if (dryRun === true) {
        return { cambiato: true, aggiunti, rimossi, dryRun: true, configVersion: doc.config?.configVersion || null };
    }

    if (!toccaManifest) {
        await AddonConfig.updateOne(
            { uuid, 'profiles.id': String(profiloId) },
            { $set: { 'profiles.$.catalogs': catalogs }, $push: { cataloghiStorico: { $each: [voceStorico], $slice: -50 } } }
        );
        return { cambiato: true, aggiunti, rimossi, configVersion: doc.config?.configVersion || null };
    }

    const nextFingerprint = buildManifestFingerprint({
        activeProfileId: attivo,
        profiles: profiliDopo,
        customCatalogs: doc.customCatalogs || []
    });
    const previousFingerprint = typeof doc.config?.manifestFingerprint === 'string' ? doc.config.manifestFingerprint : null;
    const manifestChanged = !previousFingerprint || previousFingerprint !== nextFingerprint;
    const configVersion = manifestChanged ? nanoid(8) : (doc.config?.configVersion || nanoid(8));
    voceStorico.configVersion = configVersion;
    await AddonConfig.updateOne(
        { uuid, 'profiles.id': String(profiloId) },
        {
            $set: {
                'profiles.$.catalogs': catalogs,
                'config.manifestFingerprint': nextFingerprint,
                'config.configVersion': configVersion,
                'config.pendingStremioResync': manifestChanged ? true : Boolean(doc.config?.pendingStremioResync)
            },
            $push: { cataloghiStorico: { $each: [voceStorico], $slice: -50 } }
        }
    );
    return { cambiato: true, aggiunti, rimossi, configVersion, manifestChanged };
}

/**
 * GET /api/agent/v1/cataloghi/storico — log leggero delle modifiche ai cataloghi attivi
 * (attivazioni, riordini, riconciliazioni, creazioni): [{ il, configVersion, origine, cambi }].
 */
async function leggiStoricoCataloghi({ userId, profileId = null, limit = 20 } = {}) {
    const { accountDi } = require('../configurazione');
    const account = await accountDi(userId).catch(() => null);
    const uuid = account?.addonUuid || null;
    if (!uuid) return { storico: [] };
    const doc = await AddonConfig.findOne({ uuid }).lean();
    const storico = Array.isArray(doc?.cataloghiStorico) ? doc.cataloghiStorico : [];
    let lim = Number(limit);
    if (!Number.isInteger(lim) || lim < 1) lim = 20;
    lim = Math.min(lim, 50);
    const filtrato = profileId ? storico.filter(v => !v.profilo || String(v.profilo) === String(profileId)) : storico;
    return {
        storico: filtrato.slice(-lim).reverse().map(v => ({
            il: v.il instanceof Date ? v.il.toISOString() : (v.il || null),
            configVersion: v.configVersion || null,
            origine: v.origine || 'pannello',
            profilo: v.profilo || null,
            cambi: Array.isArray(v.cambi) ? v.cambi : []
        }))
    };
}

function chiaveDaMetaCatalogo(meta, tipoStremio) {
    // Gli id della libreria Stremio arrivano in forme diverse: `tmdb:123`,
    // `tmdb: 123 ` (con spazi), `tmdb:tv:123`, numeri nudi, `tt…`, `kitsu:…`.
    const grezzo = String(meta?.id ?? '').trim();
    const mediumDefault = tipoStremio === 'series' || meta?.type === 'series' || meta?.type === 'tv' ? 'tv' : 'movie';
    let m = /^tmdb:\s*(movie|tv|series):\s*(\d+)$/i.exec(grezzo);
    if (m) {
        const medio = m[1].toLowerCase() === 'movie' ? 'movie' : 'tv';
        return medio + ':' + m[2];
    }
    m = /^tmdb:\s*(\d+)$/i.exec(grezzo);
    if (m) return mediumDefault + ':' + m[1];
    if (/^\d+$/.test(grezzo)) return mediumDefault + ':' + grezzo;
    const numerico = meta?.tmdbId ?? meta?.tmdb_id ?? meta?.rawTMDB?.id;
    if (numerico !== undefined && numerico !== null && Number.isInteger(Number(numerico)) && Number(numerico) > 0) {
        return mediumDefault + ':' + String(Number(numerico));
    }
    return null;
}

/**
 * POST /api/profilo/cataloghi/valuta { ids: [..], profileId? } — metriche di scelta per i
 * cataloghi (handoff v8 §3): totale, votoMedio, quotaSotto7, quotaAnime, esempi. Usa lo
 * stesso serving e la stessa cache dell'anteprima: nessuna chiamata esterna dedicata.
 */
async function valutaCataloghi({ userConfig, ids, profileId = null } = {}) {
    if (!Array.isArray(ids) || ids.length === 0 || ids.length > 30 || ids.some(id => typeof id !== 'string' || !id.trim())) {
        throw errore('richiesta_non_valida', 'Il campo ids è obbligatorio: array di 1..30 identificatori stringa.');
    }
    const contesto = await contestoEsplora(userConfig, profileId);
    const { contestoDi } = require('./context');
    const profileContext = await contestoDi({
        userId: userConfig.userId,
        profileId: contesto.profiloId,
        addonUuid: userConfig.addonUuid,
        user: userConfig
    });
    const fullUserConfig = { ...userConfig, activeProfileId: contesto.profiloId, context: profileContext };
    const { catalogHandler } = require('../stremio/catalogHandler');
    const { leggiMetaSemiBatch } = require('../cura');
    const hostUrl = 'http://localhost:' + String(process.env.PORT || 7000);
    const valutazioni = [];

    for (const idGrezzo of ids) {
        const id = idGrezzo.trim();
        const trovato = trovaDefinizione(id, contesto);
        if (!trovato) {
            valutazioni.push({ id, errore: 'catalogo_sconosciuto' });
            continue;
        }
        const tipoStremio = voceDi(trovato.definizione, trovato.fonte, contesto).stremioType || 'movie';
        const catalogoAnime = id === 'yaca_watchlist_anime' || id.startsWith('preset_anime') || /anime/i.test(id) && trovato.fonte === 'watchlist';
        try {
            const esito = await catalogHandler({ id, type: tipoStremio, extra: { skip: 0 } }, fullUserConfig, hostUrl);
            const metas = Array.isArray(esito?.metas) ? esito.metas.slice(0, 20) : [];
            const chiavi = metas.map(m => chiaveDaMetaCatalogo(m, tipoStremio));
            const metaMappa = await leggiMetaSemiBatch(chiavi.filter(Boolean));
            let somma = 0; let sotto7 = 0; let anime = 0; let conVoto = 0; let conAnimeInfo = 0;
            for (let i = 0; i < metas.length; i += 1) {
                const m = metas[i];
                const info = chiavi[i] ? metaMappa.get(chiavi[i]) : null;
                // Il voto entra nel denominatore solo quando esiste (titolo senza voto ≠ voto 0).
                const votoGrezzo = info?.voto ?? m.vote_average ?? m.voto ?? m.rating ?? null;
                const voto = Number(votoGrezzo);
                if (votoGrezzo !== null && votoGrezzo !== undefined && Number.isFinite(voto) && voto > 0) {
                    conVoto += 1; somma += voto; if (voto < 7) sotto7 += 1;
                }
                const animeNoto = info !== null && info !== undefined
                    ? Boolean(info.anime)
                    : (m.anime === true || m.is_anime === true || catalogoAnime);
                if (info !== null && info !== undefined) conAnimeInfo += 1;
                else if (m.anime !== undefined || m.is_anime !== undefined || catalogoAnime) conAnimeInfo += 1;
                if (animeNoto) anime += 1;
            }
            valutazioni.push({
                id,
                totale: metas.length,
                votoMedio: conVoto > 0 ? Math.round((somma / conVoto) * 10) / 10 : null,
                quotaSotto7: conVoto > 0 ? Math.round((sotto7 / conVoto) * 100) / 100 : null,
                quotaAnime: conAnimeInfo > 0 ? Math.round((anime / conAnimeInfo) * 100) / 100 : null,
                esempi: metas.slice(0, 3).map(m => String(m.name || '').replace(/ · ITA$/, ''))
            });
        } catch (err) {
            valutazioni.push({ id, errore: err?.message || 'valutazione fallita' });
        }
    }
    return { profiloId: contesto.profiloId, valutazioni };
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
    riordinaCataloghi,
    valutaCataloghi,
    riconciliaCataloghiProfilo,
    leggiStoricoCataloghi,
    calcolaCambiCataloghi,
    vociAttiveEffettive,
    attiviDaVoci
};
