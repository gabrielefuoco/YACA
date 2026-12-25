/**
 * src/stremio/profiliStremio.js
 *
 * Sotto-profili Stremio (handoff v6 §3) — feature **solo Stremio Supporters**, trattata con
 * feature-detect: su un account free (o con il solo «Master Profile») le risposte sono
 * `{ supportati: false, profili: [master] }` senza errori, e YACA resta sul modello a profili
 * YACA. I profili **locali** di Stremio Windows non passano dall'API account e non sono
 * raggiungibili da qui.
 *
 * **Cosa è verificato e cosa no.** `getUser.premiumPrefs.userProfiles` e `premium_expire`
 * sono stati osservati sull'account reale (25/12/2026); `premiumPrefs/getProfilesAddons` e
 * `setProfileAddons` sono trattati come non ufficiali: qualunque forma inattesa ricade su
 * «non supportati» con un motivo leggibile, mai su un errore 500.
 *
 * **Cosa non esce.** Gli addon dei sotto-profili si espongono sanificati (stessi campi del
 * §1: nessun `transportUrl`, nessun token) e le scritture passano da snapshot e shrink guard.
 */
const api = require('./accountApi');
const { ErroreStremio } = api;
const snapshotStore = require('./snapshotStremio');
const { accountDi } = require('../configurazione');
const addonGestione = require('./gestioneAddon');

function clone(valore) {
    return valore === undefined || valore === null ? valore : JSON.parse(JSON.stringify(valore));
}

function erroreNonValido(message) {
    return new ErroreStremio('richiesta_non_valida', message, { status: 400 });
}

function erroreNonTrovato(message) {
    return new ErroreStremio('non_trovato', message, { status: 404 });
}

/** `premium_expire` valido e nel futuro ⇒ account Supporters. `0001-01-01` = mai stato premium. */
function premiumAttivo(user) {
    const raw = user?.premium_expire;
    if (!raw) return false;
    const d = new Date(raw);
    if (Number.isNaN(d.getTime())) return false;
    if (d.getUTCFullYear() <= 1) return false;
    return d.getTime() > Date.now();
}

const PROFILO_MASTER_FALLBACK = Object.freeze({
    id: 'master',
    nome: 'Master Profile',
    avatar: null,
    pin: false,
    èMaster: true
});

/**
 * Normalizza `premiumPrefs.userProfiles`: mai il PIN, solo `hasPin`.
 *
 * La forma reale (verificata il 25/12/2026 su account reale) è una **mappa**
 * `id → { name, hasPin, avatar }` (una sola voce «Master Profile» su account free); si
 * accetta anche l'array (con `id` esplicito o l'indice come id). La lista non è **mai**
 * vuota: senza voci si restituisce il Master di fallback, così `collegaProfilo` e le rotte
 * addon hanno sempre un id reale da confrontare.
 */
function normalizzaProfili(user) {
    const raw = user?.premiumPrefs?.userProfiles;
    const voci = [];
    if (Array.isArray(raw)) {
        raw.forEach((p, idx) => {
            const id = p?.id !== undefined && p?.id !== null && String(p.id).trim() !== ''
                ? String(p.id)
                : String(idx);
            voci.push({ id, p: p || {} });
        });
    } else if (raw && typeof raw === 'object') {
        for (const [chiave, p] of Object.entries(raw)) {
            const id = (p && p.id !== undefined && p.id !== null && String(p.id).trim() !== '')
                ? String(p.id)
                : String(chiave);
            voci.push({ id, p: p || {} });
        }
    }
    if (voci.length === 0) return [{ ...PROFILO_MASTER_FALLBACK }];

    return voci.map(({ id, p }, idx) => {
        const nome = typeof p?.name === 'string' && p.name.trim() ? p.name.trim() : `Profilo ${idx + 1}`;
        return {
            id,
            nome,
            avatar: p?.avatar ?? null,
            pin: p?.hasPin === true || p?.hasPIN === true || Boolean(p?.pin),
            èMaster: idx === 0 || /master/i.test(nome)
        };
    });
}

async function datiAccount(userId) {
    const account = await accountDi(userId);
    const addonUuid = account?.addonUuid || null;
    let profiliYaca = [];
    if (addonUuid) {
        try {
            const AddonConfig = require('../models/AddonConfig');
            const doc = await AddonConfig.findOne({ uuid: addonUuid }).lean();
            profiliYaca = Array.isArray(doc?.profiles) ? doc.profiles : [];
        } catch (_err) {
            profiliYaca = [];
        }
    }
    return { account, addonUuid, profiliYaca };
}

async function elencaProfili({ userId, authKey }) {
    const user = await api.utenteStremio(authKey);
    const profili = normalizzaProfili(user);
    const premium = premiumAttivo(user);
    const supportati = premium || profili.length > 1;

    const { profiliYaca } = await datiAccount(userId);
    const collegamenti = profiliYaca
        .filter(p => p?.stremioProfiloId)
        .map(p => ({ profileId: String(p.id), stremioProfiloId: String(p.stremioProfiloId) }));
    const attivo = profiliYaca.find(p => p && (p.id === 'global' || p.attivo === true)) || profiliYaca[0] || null;
    const collegatoAttivo = attivo?.stremioProfiloId
        ? profili.find(p => p.id === String(attivo.stremioProfiloId))
        : null;
    const profiloCorrente = collegatoAttivo || profili.find(p => p.èMaster) || profili[0] || null;

    return {
        supportati,
        premium,
        profiloCorrente,
        profili,
        collegamenti
    };
}

function estraiAddonDaRisposta(result, stremioProfiloId) {
    if (Array.isArray(result)) return { supportati: true, addons: result };
    if (!result || typeof result !== 'object') return { supportati: false, addons: null };
    const perProfilo = result[String(stremioProfiloId)];
    if (Array.isArray(perProfilo)) return { supportati: true, addons: perProfilo };
    if (Array.isArray(result.addons)) return { supportati: true, addons: result.addons };
    if (Array.isArray(result.profilesAddons)) {
        const trovato = result.profilesAddons.find?.(v => String(v?.profileId ?? v?.id) === String(stremioProfiloId));
        if (trovato && Array.isArray(trovato.addons)) return { supportati: true, addons: trovato.addons };
    }
    return { supportati: false, addons: null };
}

/**
 * Verifica che `stremioProfiloId` esista davvero tra i profili dell'account Stremio.
 * Un id inventato — o profili non leggibili — dà `404 non_trovato`: non deve passare in
 * silenzio (collaudo v6-fix §4).
 */
async function verificaProfiloStremio(authKey, stremioProfiloId) {
    const id = String(stremioProfiloId ?? '').trim();
    if (!id) throw erroreNonValido('stremioProfiloId mancante.');
    let profili;
    try {
        profili = normalizzaProfili(await api.utenteStremio(authKey));
    } catch (err) {
        if (err?.code === 'stremio_credenziale_rifiutata') throw err;
        throw erroreNonTrovato(`Sotto-profilo Stremio non trovato: ${id}.`);
    }
    if (!profili.some(p => p.id === id)) {
        throw erroreNonTrovato(`Sotto-profilo Stremio non trovato: ${id}.`);
    }
    return profili;
}

/** Addon (sanificati) di un sotto-profilo. Su endpoint mancante o forma inattesa: `supportati: false`. */
async function leggiAddonProfilo({ authKey, stremioProfiloId }) {
    if (!stremioProfiloId) throw erroreNonValido('stremioProfiloId mancante.');
    await verificaProfiloStremio(authKey, stremioProfiloId);
    try {
        const result = await api.leggiAddonProfilo(authKey);
        const { supportati, addons } = estraiAddonDaRisposta(result, stremioProfiloId);
        if (!supportati) {
            return { supportati: false, stremioProfiloId: String(stremioProfiloId), addon: [] };
        }
        return {
            supportati: true,
            stremioProfiloId: String(stremioProfiloId),
            addon: addonGestione.sanificaCollezione(addons)
        };
    } catch (err) {
        if (err?.code === 'stremio_credenziale_rifiutata') throw err;
        return {
            supportati: false,
            stremioProfiloId: String(stremioProfiloId),
            addon: [],
            motivo: err?.message || 'addon per profilo non disponibili'
        };
    }
}

async function leggiGrezziProfilo(authKey, stremioProfiloId) {
    await verificaProfiloStremio(authKey, stremioProfiloId);
    const nonSupportato = () => new ErroreStremio(
        'non_supportato',
        'Sotto-profili Stremio non disponibili su questo account o con questa API.',
        { status: 409 }
    );
    let result;
    try {
        result = await api.leggiAddonProfilo(authKey);
    } catch (err) {
        if (err?.code === 'stremio_credenziale_rifiutata') throw err;
        throw nonSupportato();
    }
    const { supportati, addons } = estraiAddonDaRisposta(result, stremioProfiloId);
    if (!supportati) throw nonSupportato();
    return Array.isArray(addons) ? addons : [];
}

async function scriviProfiloProtetto({ userId, authKey, stremioProfiloId, prima, dopo, causa }) {
    if (addonGestione.violaShrinkGuard(prima, dopo)) {
        throw new ErroreStremio(
            'addon_collezione_sospetta',
            "La modifica rimuoverebbe troppi addon del sotto-profilo: confermare con force.",
            { status: 409 }
        );
    }
    const snapshot = await snapshotStore.creaSnapshot({
        owner: userId,
        tipo: 'addon-profilo',
        scope: stremioProfiloId,
        causa,
        riepilogo: { totale: prima.length },
        dati: { addons: clone(prima), stremioProfiloId: String(stremioProfiloId) }
    });
    await api.scriviAddonProfilo(authKey, stremioProfiloId, dopo);
    return snapshot;
}

/**
 * Modifica gli addon di un sotto-profilo: `installa` (da URL), `aggiorna` (rilegge il
 * manifest installato), `modifica` (abilita/disabilita/riordina), `rimuovi`.
 */
async function modificaAddonProfilo({ userId, authKey, stremioProfiloId, azione, id, url, abilitato, ordine, force = false, dryRun = false }) {
    if (!stremioProfiloId) throw erroreNonValido('stremioProfiloId mancante.');
    const azioni = ['installa', 'aggiorna', 'modifica', 'rimuovi'];
    if (!azioni.includes(azione)) {
        throw erroreNonValido(`azione non valida: ammesse ${azioni.join(', ')}.`);
    }
    const prima = clone(await leggiGrezziProfilo(authKey, stremioProfiloId));
    const dopo = clone(prima);
    let esito = {};

    if (azione === 'installa') {
        const problema = addonGestione.validaUrlManifest(url);
        if (problema) throw erroreNonValido(`URL manifest non valida: ${problema}.`);
        const manifest = addonGestione.sanificaManifest(await addonGestione.scaricaManifest(url.trim()));
        const indice = dopo.findIndex(a => a?.transportUrl === url.trim() || a?.manifest?.id === manifest.id);
        if (dryRun) return { dryRun: true, anteprima: { id: manifest.id, nome: manifest.name, versione: manifest.version, giaInstallato: indice !== -1 } };
        if (indice !== -1) {
            dopo[indice] = { ...dopo[indice], transportUrl: url.trim(), manifest };
        } else {
            dopo.push({ transportUrl: url.trim(), transportName: 'http', manifest, flags: { official: false, protected: false } });
        }
        esito = { id: manifest.id, versione: manifest.version };
    } else {
        const indice = dopo.findIndex(a => a?.manifest?.id === id);
        if (indice === -1) throw erroreNonTrovato(`Addon non trovato nel sotto-profilo: ${id}.`);

        if (azione === 'aggiorna') {
            const problema = addonGestione.validaUrlManifest(dopo[indice].transportUrl);
            if (problema) throw erroreNonValido(`URL dell'addon non ricontrollabile: ${problema}.`);
            const manifest = addonGestione.sanificaManifest(await addonGestione.scaricaManifest(dopo[indice].transportUrl));
            esito = { id: manifest.id, daVersione: dopo[indice]?.manifest?.version || null, aVersione: manifest.version };
            dopo[indice] = { ...dopo[indice], manifest };
        } else if (azione === 'modifica') {
            if (abilitato === undefined && ordine === undefined) {
                throw erroreNonValido('Serve almeno un campo fra `abilitato` e `ordine`.');
            }
            if (abilitato !== undefined) {
                if (typeof abilitato !== 'boolean') throw erroreNonValido('`abilitato` deve essere booleano.');
                const flags = { ...(dopo[indice].flags || {}), official: dopo[indice].flags?.official === true, protected: dopo[indice].flags?.protected === true };
                if (abilitato) delete flags.disabled;
                else flags.disabled = true;
                dopo[indice] = { ...dopo[indice], flags };
            }
            if (ordine !== undefined) {
                if (!Number.isInteger(ordine) || ordine < 0 || ordine >= dopo.length) {
                    throw erroreNonValido(`\`ordine\` deve essere un intero tra 0 e ${dopo.length - 1}.`);
                }
                const [voce] = dopo.splice(indice, 1);
                dopo.splice(ordine, 0, voce);
            }
            const posizione = dopo.findIndex(a => a?.manifest?.id === id);
            esito = { addon: addonGestione.sanificaAddon(dopo[posizione], posizione) };
        } else if (azione === 'rimuovi') {
            if (dryRun) return { dryRun: true, anteprima: { id, azione: 'rimuovi' } };
            dopo.splice(indice, 1);
            esito = { rimosso: id };
        }
    }

    const snapshot = await scriviProfiloProtetto({
        userId,
        authKey,
        stremioProfiloId,
        prima: force === true && azione === 'rimuovi' ? [] : prima,
        dopo,
        causa: `${azione}-addon-profilo:${stremioProfiloId}`
    });
    return {
        success: true,
        supportati: true,
        stremioProfiloId: String(stremioProfiloId),
        ...esito,
        addon: addonGestione.sanificaCollezione(dopo),
        snapshot
    };
}

/**
 * Collega/sgancia un profilo YACA a un sotto-profilo Stremio (`stremioProfiloId: null` =
 * sgancio → si torna al Master). Se l'account non è Supporters, il collegamento viene
 * rifiutato con `non_supportato` solo quando l'id non esiste tra i profili Stremio: il
 * salvataggio resta possibile anche su account free (l'id del Master è valido).
 */
async function collegaProfilo({ userId, authKey, profileId, stremioProfiloId }) {
    const { impostaProfiloStremio } = require('../profile/anagrafica');
    const valore = stremioProfiloId === undefined || stremioProfiloId === null || String(stremioProfiloId).trim() === ''
        ? null
        : String(stremioProfiloId).trim();

    // Solo id reali: `normalizzaProfili` restituisce sempre almeno il Master, quindi una
    // lista vuota non è più una scusa per accettare qualunque stringa.
    if (valore) await verificaProfiloStremio(authKey, valore);

    const esito = await impostaProfiloStremio({ userId, profileId, stremioProfiloId: valore });
    return {
        success: true,
        profileId: String(esito.profilo.id),
        stremioProfiloId: esito.profilo.stremioProfiloId || null
    };
}

/**
 * Copia gli addon di un sotto-profilo Stremio in un altro (usato da `duplica profilo`).
 * `modalita: 'append'` aggiunge i mancanti (dedupe per `transportUrl`), `'overwrite'`
 * sostituisce la lista di destinazione. Su account non Supporters: `{ supportati: false }`.
 */
async function clonaAddonTraProfili({ userId, authKey, sorgenteStremioProfiloId, destinazioneStremioProfiloId, modalita = 'append' }) {
    if (!sorgenteStremioProfiloId || !destinazioneStremioProfiloId) {
        throw erroreNonValido('Servono `sorgenteStremioProfiloId` e `destinazioneStremioProfiloId`.');
    }
    if (String(sorgenteStremioProfiloId) === String(destinazioneStremioProfiloId)) {
        throw erroreNonValido('Sorgente e destinazione coincidono.');
    }
    const modo = modalita === 'overwrite' ? 'overwrite' : 'append';

    let sorgente;
    let destinazione;
    try {
        sorgente = clone(await leggiGrezziProfilo(authKey, sorgenteStremioProfiloId));
        destinazione = clone(await leggiGrezziProfilo(authKey, destinazioneStremioProfiloId));
    } catch (err) {
        if (err?.code === 'non_supportato') {
            return { supportati: false, copiati: 0, motivo: err.message };
        }
        throw err;
    }

    let dopo = clone(destinazione);
    if (modo === 'overwrite') {
        dopo = clone(sorgente);
    } else {
        const urlPresenti = new Set(dopo.map(a => a?.transportUrl));
        const idPresenti = new Set(dopo.map(a => a?.manifest?.id));
        for (const addon of sorgente) {
            if (urlPresenti.has(addon?.transportUrl) || idPresenti.has(addon?.manifest?.id)) continue;
            dopo.push(clone(addon));
        }
    }
    const copiati = dopo.length - destinazione.length;

    if (copiati <= 0 && modo === 'append') {
        return { supportati: true, copiati: 0, totale: destinazione.length, addon: addonGestione.sanificaCollezione(destinazione) };
    }

    const snapshot = await scriviProfiloProtetto({
        userId,
        authKey,
        stremioProfiloId: destinazioneStremioProfiloId,
        prima: destinazione,
        dopo,
        causa: `clona-addon:${sorgenteStremioProfiloId}->${destinazioneStremioProfiloId}`
    });
    return {
        supportati: true,
        copiati: modo === 'overwrite' ? sorgente.length : copiati,
        totale: dopo.length,
        modalita: modo,
        addon: addonGestione.sanificaCollezione(dopo),
        snapshot
    };
}

module.exports = {
    PROFILO_MASTER_FALLBACK,
    premiumAttivo,
    normalizzaProfili,
    verificaProfiloStremio,
    elencaProfili,
    leggiAddonProfilo,
    modificaAddonProfilo,
    collegaProfilo,
    clonaAddonTraProfili
};
