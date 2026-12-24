/**
 * src/profile/cataloghiManuali.js
 *
 * Gestione dei cataloghi manuali (creazioni di Esplora con lista esplicita di titoli
 * scelta a mano, indipendente dalla cura e dal motore).
 *
 * Perché gli id sono sempre tipizzati: TMDB condivide gli id numerici fra film e serie
 * (`1420` = *Breakfast on Pluto* film / *New Girl* serie). Un numero nudo è ambiguo e
 * silenziosamente sbagliato: si accettano solo chiavi canoniche `movie:<id>` / `tv:<id>`
 * oppure oggetti `{ tmdbId, medium }` (o `{ key, ... }`, dove la chiave comanda).
 */

const { nanoid } = require('nanoid');
const AddonConfig = require('../models/AddonConfig');
const { profiloBersaglio } = require('./cataloghiEsplora');
const { risolviProfiloAttivo } = require('./door');
const { buildManifestFingerprint } = require('../stremio/fingerprint');

const MAX_TITOLI_MANUALI = 200;
const MAX_NOME_MANUALE = 80;
const TIPI_MANUALI = Object.freeze(['movie', 'series', 'anime', 'bambini']);
const CHIAVE_CANONICA_RE = /^(movie|tv):([1-9]\d*)$/;

function erroreManuale(code, message, status = 400) {
    const err = new Error(message);
    err.name = 'ErroreCatalogoManuale';
    err.code = code;
    err.status = status;
    return err;
}

function normalizzaMedium(valore) {
    if (typeof valore !== 'string') return null;
    const pulito = valore.trim().toLowerCase();
    if (pulito === 'movie') return 'movie';
    if (pulito === 'tv' || pulito === 'series') return 'tv';
    return null;
}

/**
 * Converte un elemento della lista `titoli` nella sua chiave canonica `movie:<id>` / `tv:<id>`.
 * Rifiuta i numeri nudi, le stringhe senza prefisso, i prefissi diversi da `movie:`/`tv:`,
 * e gli oggetti privi di `medium` (salvo `key` valida, che comanda sempre).
 */
function normalizzaChiaveTitolo(voce) {
    if (typeof voce === 'string') {
        const pulita = voce.trim();
        const match = pulita.match(CHIAVE_CANONICA_RE);
        if (!match) {
            throw erroreManuale(
                'richiesta_non_valida',
                `Chiave titolo non valida (${pulita}): usa \`movie:<id>\` o \`tv:<id>\` (minuscolo, intero positivo). Gli id numerici nudi non sono ammessi.`
            );
        }
        return { key: `${match[1]}:${match[2]}`, tmdbId: Number(match[2]), medium: match[1] };
    }

    if (voce && typeof voce === 'object' && !Array.isArray(voce)) {
        // La chiave comanda: se è presente una `key`, ha la precedenza su tmdbId/medium.
        if (voce.key !== undefined && voce.key !== null) {
            if (typeof voce.key !== 'string') {
                throw erroreManuale(
                    'richiesta_non_valida',
                    'Campo `key` non valido: deve essere una stringa nel formato `movie:<id>` o `tv:<id>`.'
                );
            }
            return normalizzaChiaveTitolo(voce.key);
        }

        const tmdbId = Number(voce.tmdbId);
        if (!Number.isSafeInteger(tmdbId) || tmdbId <= 0 || typeof voce.tmdbId === 'boolean') {
            throw erroreManuale(
                'richiesta_non_valida',
                'Oggetto titolo non valido: `tmdbId` deve essere un intero positivo.'
            );
        }
        const medium = normalizzaMedium(voce.medium);
        if (!medium) {
            throw erroreManuale(
                'richiesta_non_valida',
                `Medium obbligatorio e non valido per tmdbId ${tmdbId}: indica \`movie\`, \`tv\` o \`series\`.`
            );
        }
        return { key: `${medium}:${tmdbId}`, tmdbId, medium };
    }

    throw erroreManuale(
        'richiesta_non_valida',
        'Elemento titolo non valido: gli id numerici nudi non sono ammessi. Usa `movie:<id>` / `tv:<id>` oppure `{ tmdbId, medium }`.'
    );
}

/**
 * Valida la lista `titoli`: non vuota, entro il tetto, senza duplicati canonici,
 * e con ogni chiave esistente nell'indice per il medium dichiarato.
 */
async function validaTitoliManuali(titoliGrezzi) {
    if (!Array.isArray(titoliGrezzi)) {
        throw erroreManuale('richiesta_non_valida', 'Il campo `titoli` è obbligatorio e deve essere un array.');
    }
    if (titoliGrezzi.length === 0) {
        throw erroreManuale('richiesta_non_valida', 'Il campo `titoli` non può essere vuoto.');
    }
    if (titoliGrezzi.length > MAX_TITOLI_MANUALI) {
        throw erroreManuale(
            'richiesta_non_valida',
            `Troppi titoli (${titoliGrezzi.length}): massimo ${MAX_TITOLI_MANUALI} per catalogo manuale.`
        );
    }

    const visti = new Set();
    const normalizzati = [];
    for (const voce of titoliGrezzi) {
        const entry = normalizzaChiaveTitolo(voce);
        if (visti.has(entry.key)) {
            throw erroreManuale(
                'richiesta_non_valida',
                `Titolo duplicato: \`${entry.key}\` compare più di una volta.`
            );
        }
        visti.add(entry.key);
        normalizzati.push(entry);
    }

    let indice = null;
    try {
        indice = require('../indice');
    } catch (_err) {
        indice = null;
    }
    if (!indice || typeof indice.getById !== 'function') {
        throw erroreManuale('non_disponibile', "L'indice non è disponibile per verificare i titoli.", 500);
    }

    for (const entry of normalizzati) {
        let trovato = null;
        try {
            trovato = await indice.getById(entry.tmdbId, entry.medium);
        } catch (_err) {
            throw erroreManuale('non_disponibile', "Errore durante la verifica nell'indice.", 500);
        }
        if (!trovato) {
            throw erroreManuale(
                'richiesta_non_valida',
                `Titolo inesistente nell'indice per quel medium: \`${entry.key}\`.`
            );
        }
    }

    return normalizzati.map(e => e.key);
}

function validaNome(nome) {
    if (typeof nome !== 'string' || !nome.trim()) {
        throw erroreManuale('richiesta_non_valida', 'Il campo `nome` è obbligatorio e deve essere una stringa non vuota.');
    }
    const pulito = nome.trim();
    if (pulito.length > MAX_NOME_MANUALE) {
        throw erroreManuale('richiesta_non_valida', `Il nome del catalogo supera i ${MAX_NOME_MANUALE} caratteri.`);
    }
    return pulito;
}

function validaTipo(tipo) {
    if (typeof tipo !== 'string') {
        throw erroreManuale(
            'richiesta_non_valida',
            `Il campo \`tipo\` è obbligatorio. Valori ammessi: ${TIPI_MANUALI.join(', ')}.`
        );
    }
    const pulito = tipo.trim().toLowerCase();
    if (!TIPI_MANUALI.includes(pulito)) {
        throw erroreManuale(
            'richiesta_non_valida',
            `Tipo non valido (${tipo}). Valori ammessi: ${TIPI_MANUALI.join(', ')}.`
        );
    }
    return pulito;
}

/**
 * Converte il tipo API (`movie | series | anime | bambini`) nei campi del subdocumento
 * `catalogSchema` compatibili con Stremio (`type: 'movie' | 'series'`, `isAnime`, `isKids`).
 * Per `anime` e `bambini` il medium di Stremio è derivato dai titoli (Stremio non ha `type: 'anime'`).
 */
function campiSchemaPerTipo(tipo, titoli = []) {
    if (tipo === 'movie') return { type: 'movie', isAnime: false, isKids: false };
    if (tipo === 'series') return { type: 'series', isAnime: false, isKids: false };
    const tuttiTv = Array.isArray(titoli) && titoli.length > 0 && titoli.every(k => k.startsWith('tv:'));
    const tuttiMovie = Array.isArray(titoli) && titoli.length > 0 && titoli.every(k => k.startsWith('movie:'));
    if (tipo === 'anime') {
        return { type: tuttiMovie ? 'movie' : 'series', isAnime: true, isKids: false };
    }
    // bambini
    return { type: tuttiTv ? 'series' : 'movie', isAnime: false, isKids: true };
}

function tipoManualeDi(def) {
    if (def?.isAnime === true) return 'anime';
    if (def?.isKids === true) return 'bambini';
    return def?.type === 'series' ? 'series' : 'movie';
}

function vistaManuale(def, attiviSet) {
    return {
        id: String(def.id),
        nome: def.name || '',
        tipo: tipoManualeDi(def),
        titoli: Array.isArray(def.titoli) ? [...def.titoli] : [],
        attivo: attiviSet.has(String(def.id))
    };
}

function idsAttiviProfilo(profilo) {
    if (!Array.isArray(profilo?.catalogs)) return new Set();
    return new Set(profilo.catalogs.map(v => String(v?.id)).filter(Boolean));
}

function eCatalogoManuale(def) {
    return Boolean(def && def.id && def.source === 'manuale');
}

async function aggiornaManifestSeNecessario({ uuid, userConfig, profiles, customCatalogs }) {
    const activeProfileId = risolviProfiloAttivo({ userConfig });
    const nextFingerprint = buildManifestFingerprint({
        activeProfileId,
        profiles,
        customCatalogs
    });
    const previousFingerprint = typeof userConfig?.manifestFingerprint === 'string'
        ? userConfig.manifestFingerprint
        : null;
    const manifestChanged = !previousFingerprint || previousFingerprint !== nextFingerprint;
    if (!manifestChanged) return null;

    return {
        'config.manifestFingerprint': nextFingerprint,
        'config.configVersion': nanoid(8),
        'config.pendingStremioResync': true
    };
}

async function elencaCataloghiManuali({ userConfig, profileId = null }) {
    if (!userConfig) throw erroreManuale('non_trovato', 'Account utente non trovato.', 404);
    const profilo = profiloBersaglio(userConfig, profileId);
    if (!profilo) throw erroreManuale('non_trovato', 'Profilo non trovato.', 404);

    const attivi = idsAttiviProfilo(profilo);
    const cataloghi = (Array.isArray(userConfig.customCatalogs) ? userConfig.customCatalogs : [])
        .filter(eCatalogoManuale)
        .map(def => vistaManuale(def, attivi));

    return { profileId: String(profilo.id), cataloghi };
}

async function creaCatalogoManuale({ userConfig, profileId = null, nome, tipo, titoli }) {
    if (!userConfig?.addonUuid) throw erroreManuale('non_trovato', 'Account utente non trovato.', 404);
    const profilo = profiloBersaglio(userConfig, profileId);
    if (!profilo) throw erroreManuale('non_trovato', 'Profilo non trovato.', 404);

    const nomeValido = validaNome(nome);
    const tipoValido = validaTipo(tipo);
    const titoliValidi = await validaTitoliManuali(titoli);
    const schemaCampi = campiSchemaPerTipo(tipoValido, titoliValidi);

    const nuovo = {
        id: `creazione_${nanoid(10)}`,
        name: nomeValido,
        source: 'manuale',
        titoli: titoliValidi,
        ...schemaCampi
    };

    await AddonConfig.updateOne(
        { uuid: userConfig.addonUuid },
        { $push: { customCatalogs: nuovo } }
    );

    return vistaManuale(nuovo, new Set());
}

async function modificaCatalogoManuale({ userConfig, id, profileId = null, nome, tipo, titoli }) {
    if (!userConfig?.addonUuid) throw erroreManuale('non_trovato', 'Account utente non trovato.', 404);
    const profilo = profiloBersaglio(userConfig, profileId);
    if (!profilo) throw erroreManuale('non_trovato', 'Profilo non trovato.', 404);

    const elenco = Array.isArray(userConfig.customCatalogs) ? userConfig.customCatalogs : [];
    const idx = elenco.findIndex(def => eCatalogoManuale(def) && String(def.id) === String(id));
    if (idx === -1) {
        throw erroreManuale('non_trovato', `Catalogo manuale non trovato: ${id}.`, 404);
    }

    const haNome = nome !== undefined;
    const haTipo = tipo !== undefined;
    const haTitoli = titoli !== undefined;
    if (!haNome && !haTipo && !haTitoli) {
        throw erroreManuale('richiesta_non_valida', 'Indicare almeno un campo da modificare (`nome`, `tipo` o `titoli`).');
    }

    const corrente = elenco[idx];
    const aggiornato = { ...corrente };

    if (haNome) aggiornato.name = validaNome(nome);
    if (haTitoli) aggiornato.titoli = await validaTitoliManuali(titoli);

    const tipoFinale = haTipo ? validaTipo(tipo) : tipoManualeDi(corrente);
    if (haTipo || haTitoli) {
        Object.assign(aggiornato, campiSchemaPerTipo(tipoFinale, aggiornato.titoli));
    }

    const customCatalogsDopo = elenco.map((item, i) => (i === idx ? aggiornato : item));
    const $set = {
        [`customCatalogs.${idx}`]: aggiornato
    };
    const manifestFields = await aggiornaManifestSeNecessario({
        uuid: userConfig.addonUuid,
        userConfig,
        profiles: userConfig.profiles || [],
        customCatalogs: customCatalogsDopo
    });
    if (manifestFields) Object.assign($set, manifestFields);

    await AddonConfig.updateOne(
        { uuid: userConfig.addonUuid },
        { $set }
    );

    return vistaManuale(aggiornato, idsAttiviProfilo(profilo));
}

async function eliminaCatalogoManuale({ userConfig, id, profileId = null }) {
    if (!userConfig?.addonUuid) throw erroreManuale('non_trovato', 'Account utente non trovato.', 404);
    const profilo = profiloBersaglio(userConfig, profileId);
    if (!profilo) throw erroreManuale('non_trovato', 'Profilo non trovato.', 404);

    const elenco = Array.isArray(userConfig.customCatalogs) ? userConfig.customCatalogs : [];
    const trovato = elenco.find(def => eCatalogoManuale(def) && String(def.id) === String(id));
    if (!trovato) {
        throw erroreManuale('non_trovato', `Catalogo manuale non trovato: ${id}.`, 404);
    }

    const customCatalogsDopo = elenco.filter(def => String(def?.id) !== String(id));
    const profiles = Array.isArray(userConfig.profiles) ? userConfig.profiles : [];
    let rimossoDaProfili = 0;
    const profilesDopo = profiles.map(p => {
        if (!Array.isArray(p?.catalogs)) return p;
        const filtrati = p.catalogs.filter(v => String(v?.id) !== String(id));
        if (filtrati.length !== p.catalogs.length) {
            rimossoDaProfili += 1;
            return { ...p, catalogs: filtrati.map((v, i) => ({ id: v.id, ordine: i })) };
        }
        return p;
    });

    const update = {
        $pull: {
            customCatalogs: { id: String(id) },
            'profiles.$[].catalogs': { id: String(id) }
        }
    };

    const manifestFields = await aggiornaManifestSeNecessario({
        uuid: userConfig.addonUuid,
        userConfig,
        profiles: profilesDopo,
        customCatalogs: customCatalogsDopo
    });
    if (manifestFields) update.$set = manifestFields;

    await AddonConfig.updateOne({ uuid: userConfig.addonUuid }, update);

    return {
        id: String(id),
        eliminato: true,
        rimossoDaProfili
    };
}

module.exports = {
    MAX_TITOLI_MANUALI,
    MAX_NOME_MANUALE,
    TIPI_MANUALI,
    normalizzaChiaveTitolo,
    validaTitoliManuali,
    elencaCataloghiManuali,
    creaCatalogoManuale,
    modificaCatalogoManuale,
    eliminaCatalogoManuale
};
