/**
 * src/profile/anagrafica.js
 *
 * L'anagrafica dei profili di un account (ticket 04): creare, rinominare, cambiare
 * tipo, eliminare, attivare. È anche la superficie che l'app esterna userà: ogni
 * funzione riceve l'`userId` che viene dalla sessione (`req.utenteId`) e un
 * `profileId` che viene dal client, e verifica che quel profilo sia DAVVERO
 * dell'account prima di toccarlo (proprietà verificata, mai presunta).
 *
 * Invarianti:
 * - almeno un profilo per account: un account nuovo nasce con «Generale» (door.js);
 * - l'ultimo profilo non si elimina;
 * - il tipo si può cambiare (ticket 01 §2): cambiarlo **svuota la home corrente** del
 *   profilo (le righe erano nate con altre leve), la cura resta e il successivo
 *   `POST /compile` la ricostruisce col nuovo tipo (handoff v7: nessuna istantanea);
 * - ogni scrittura che cambia il manifest ricalcola l'impronta, alza `configVersion`
 *   e `pendingStremioResync` (stessa catena dell'attivazione).
 */

const { nanoid } = require('nanoid');
const AddonConfig = require('../models/AddonConfig');
const { accountDi } = require('../configurazione');
const { buildManifestFingerprint } = require('../stremio/fingerprint');
const {
    TIPI,
    NOMI_TIPI,
    TIPO_DEFAULT,
    isTipoValido,
    normalizzaTipo,
    tipoDiProfilo
} = require('./tipo');
const { profiloDiPartenza, risolviProfiloAttivo } = require('./door');

/** Lunghezza massima del nome: sufficiente a un nome leggibile, corta a sufficienza per l'interfaccia. */
const NOME_MAX = 40;

class ProfiloNonValidoError extends Error {
    constructor(message, code = 'richiesta_non_valida') {
        super(message);
        this.name = 'ProfiloNonValidoError';
        this.status = 400;
        this.code = code;
    }
}

class ProfiloNonTrovatoError extends Error {
    constructor(message = 'Profilo non trovato.') {
        super(message);
        this.name = 'ProfiloNonTrovatoError';
        this.status = 404;
        this.code = 'non_trovato';
    }
}

function piano(profilo) {
    const p = profilo && typeof profilo.toObject === 'function' ? profilo.toObject() : { ...(profilo || {}) };
    if (p.id === undefined && p._id !== undefined) p.id = String(p._id);
    delete p._id;
    return p;
}

function validaNome(nome) {
    if (typeof nome !== 'string' || !nome.trim()) {
        throw new ProfiloNonValidoError('Il campo `nome` è obbligatorio e deve essere una stringa non vuota.');
    }
    const pulito = nome.trim();
    if (pulito.length > NOME_MAX) {
        throw new ProfiloNonValidoError(`Il nome del profilo non può superare ${NOME_MAX} caratteri.`);
    }
    return pulito;
}

function validaEmoji(emoji) {
    if (emoji === undefined || emoji === null) return undefined;
    if (typeof emoji !== 'string') {
        throw new ProfiloNonValidoError('Il campo `emoji` deve essere una stringa.');
    }
    return emoji.trim().slice(0, 8);
}

function validaTipo(tipo) {
    const normalizzato = normalizzaTipo(tipo);
    if (!isTipoValido(normalizzato)) {
        throw new ProfiloNonValidoError(
            `Tipo di profilo non valido: ${tipo === undefined ? '(assente)' : String(tipo)}. Valori ammessi: ${TIPI.join(', ')}.`
        );
    }
    return normalizzato;
}

/**
 * Carica il documento e i profili dell'account. Nessun documento ⇒ nessun profilo:
 * è un 404 dichiarato, non un profilo inventato.
 */
async function documentoDi(userId) {
    if (!userId) throw new ProfiloNonTrovatoError('Account utente non trovato.');
    const account = await accountDi(userId).catch(() => null);
    const uuid = account?.addonUuid || null;
    if (!uuid) throw new ProfiloNonTrovatoError('Account utente non trovato.');
    const documento = await AddonConfig.findOne({ uuid }).lean();
    if (!documento) throw new ProfiloNonTrovatoError('Configurazione utente non trovata.');
    return { uuid, documento, profili: (documento.profiles || []).map(piano) };
}

/** Trova il profilo dell'account o solleva 404. La proprietà è verificata qui. */
function profiloDellAccount(profili, profileId) {
    const trovato = profili.find(p => p && p.id !== undefined && p.id !== null && String(p.id) === String(profileId));
    if (!trovato) throw new ProfiloNonTrovatoError(`Profilo non trovato: ${profileId === undefined ? '(assente)' : String(profileId)}.`);
    return trovato;
}

/**
 * Persiste i profili e, se il manifest è cambiato, la nuova impronta/versione.
 *
 * @returns {Promise<{profili: Array, attivo: string, configVersion: string, manifestChanged: boolean}>}
 */
async function salvaProfili({ uuid, documento, profili, activeProfileId }) {
    const config = documento.config && typeof documento.config === 'object' ? documento.config : {};
    const attivo = risolviProfiloAttivo({
        requested: activeProfileId,
        addonConfig: { profiles: profili, config: { ...config, activeProfileId } }
    });

    const nextFingerprint = buildManifestFingerprint({
        activeProfileId: attivo,
        profiles: profili,
        customCatalogs: documento.customCatalogs || []
    });
    const previousFingerprint = typeof config.manifestFingerprint === 'string' ? config.manifestFingerprint : null;
    const manifestChanged = !previousFingerprint || previousFingerprint !== nextFingerprint;
    const configVersion = manifestChanged ? nanoid(8) : (config.configVersion || nanoid(8));

    await AddonConfig.updateOne(
        { uuid },
        {
            $set: {
                profiles: profili,
                'config.activeProfileId': attivo,
                'config.manifestFingerprint': nextFingerprint,
                'config.configVersion': configVersion,
                'config.pendingStremioResync': manifestChanged
                    ? true
                    : Boolean(config.pendingStremioResync)
            }
        }
    );

    return { profili, attivo, configVersion, manifestChanged };
}

function vistaProfilo(profilo) {
    return {
        ...profilo,
        id: String(profilo.id),
        tipo: tipoDiProfilo(profilo)
    };
}

/** Elenco dei profili dell'account, con il tipo normalizzato e chi è attivo. */
async function elencaProfili({ userId } = {}) {
    const { documento, profili } = await documentoDi(userId);
    const attivo = risolviProfiloAttivo({ addonConfig: documento });
    return {
        profili: profili.map(p => ({ ...vistaProfilo(p), attivo: String(p.id) === String(attivo) })),
        attivo
    };
}

/**
 * Crea un profilo nuovo. Nome libero; il tipo è obbligatorio (nessun default muto:
 * se manca si usa `generale`, che è il tipo di partenza, ma un valore sconosciuto è 400).
 */
async function creaProfilo({ userId, nome, emoji, tipo } = {}) {
    const nomePulito = validaNome(nome);
    const emojiPulita = validaEmoji(emoji);
    const tipoScelto = tipo === undefined || tipo === null || tipo === '' ? TIPO_DEFAULT : validaTipo(tipo);

    const { uuid, documento, profili } = await documentoDi(userId);
    const nuovo = {
        ...profiloDiPartenza({ name: nomePulito, tipo: tipoScelto }),
        ...(emojiPulita ? { emoji: emojiPulita } : {})
    };
    if (profili.some(p => String(p.id) === nuovo.id)) nuovo.id = nanoid(12);

    // Un profilo nuovo non nasce attivo: l'attivazione è un gesto esplicito (e non
    // deve cambiare il manifest di chi stava guardando).
    const esito = await salvaProfili({
        uuid,
        documento,
        profili: [...profili, nuovo],
        activeProfileId: risolviProfiloAttivo({ addonConfig: documento })
    });

    return { ...esito, profilo: vistaProfilo(nuovo) };
}

/**
 * Rinomina un profilo (nome ed emoji). Il tipo non si tocca qui: ha la sua porta,
 * perché cambiarlo svuota la home corrente e la regola sta in un posto solo.
 */
async function rinominaProfilo({ userId, profileId, nome, emoji } = {}) {
    const nomePulito = nome === undefined ? undefined : validaNome(nome);
    const emojiPulita = validaEmoji(emoji);
    if (nomePulito === undefined && emojiPulita === undefined) {
        throw new ProfiloNonValidoError('Serve almeno un campo fra `nome` ed `emoji`.');
    }

    const { uuid, documento, profili } = await documentoDi(userId);
    const esistente = profiloDellAccount(profili, profileId);

    const aggiornato = {
        ...esistente,
        ...(nomePulito !== undefined ? { name: nomePulito } : {}),
        ...(emojiPulita !== undefined ? { emoji: emojiPulita } : {})
    };
    const profiliDopo = profili.map(p => (String(p.id) === String(esistente.id) ? aggiornato : p));

    const esito = await salvaProfili({
        uuid,
        documento,
        profili: profiliDopo,
        activeProfileId: risolviProfiloAttivo({ addonConfig: documento })
    });
    return { ...esito, profilo: vistaProfilo(aggiornato) };
}

/**
 * Cambia il tipo del profilo. Il tipo È modificabile (ticket 01 §2): cambiarlo svuota la
 * home corrente — quelle righe erano nate con altre leve — mentre la cura resta (è
 * un'istruzione, non una riga) e la ricostruisce il prossimo `POST /compile`.
 */
async function cambiaTipoProfilo({ userId, profileId, tipo } = {}) {
    const tipoScelto = validaTipo(tipo);

    const { uuid, documento, profili } = await documentoDi(userId);
    const esistente = profiloDellAccount(profili, profileId);
    const tipoPrima = tipoDiProfilo(esistente);
    const tipoCambiato = tipoPrima !== tipoScelto;
    const aggiornato = { ...esistente, tipo: tipoScelto };
    const profiliDopo = profili.map(p => (String(p.id) === String(esistente.id) ? aggiornato : p));

    const esito = await salvaProfili({
        uuid,
        documento,
        profili: profiliDopo,
        activeProfileId: risolviProfiloAttivo({ addonConfig: documento })
    });
    // Il tipo è cambiato: la home era nata con altre leve (anime/bambini), e una home di
    // un tipo diverso servirebbe righe sbagliate. Si svuota la home corrente del profilo
    // (il documento unico); la cura resta (è un'istruzione, non una riga). Senza Mongo
    // connesso (test, avvio degradato) non si tenta la scrittura: non c'è niente da pulire.
    if (tipoCambiato) {
        try {
            const mongoose = require('mongoose');
            if (mongoose.connection && mongoose.connection.readyState === 1) {
                const HomeCompilata = require('../cura/models/HomeCompilata');
                await HomeCompilata.deleteMany({ owner: userId, profilo: String(esistente.id) });
            }
        } catch (err) {
            console.warn('[Anagrafica] Svuotamento della home dopo cambio tipo fallito:', err.message);
        }
    }
    return { ...esito, profilo: vistaProfilo(aggiornato), homeSvuotata: tipoCambiato };
}

/**
 * Duplica un profilo esistente in un profilo nuovo (non attivo).
 *
 * Cosa viene copiato:
 * - Solo i **semi nella cronologia `WatchHistory`** del profilo indicato in `ereditaSemiDa`
 *   (tutti i segnali salvati nel documento: `loved`, `liked`, `watched`, `negative`, `library`),
 *   letti e scritti esclusivamente tramite la porta della libreria (`cronologiaDi` /
 *   `scriviBatchCronologia`). Il profilo sorgente non viene modificato.
 * - La watchlist `UserLibraryItem` NON viene duplicata: è condivisa a livello di account
 *   (chiave `addonUuid`) e `semiDi` la legge automaticamente per i profili non-`bambini`
 *   appena il profilo ha almeno una riga in `WatchHistory`. Per i profili `bambini` resta
 *   isolata per sicurezza (`isolaSemi: true`).
 * - Cura (`Cura`), home compilata (`HomeCompilata`) e profilo di gusto (`TasteProfile`) NON vengono copiati.
 */
async function duplicaProfilo({ userId, profileId, nome, emoji, tipo, ereditaSemiDa } = {}) {
    const nomePulito = validaNome(nome);
    const emojiPulita = validaEmoji(emoji);
    const tipoScelto = tipo === undefined || tipo === null || tipo === '' ? TIPO_DEFAULT : validaTipo(tipo);

    const { uuid, documento, profili } = await documentoDi(userId);
    const sorgente = profiloDellAccount(profili, profileId);

    // Regola nome duplicato: confronto case-insensitive (dopo trim) all'interno dello stesso account.
    if (profili.some(p => typeof p.name === 'string' && p.name.trim().toLowerCase() === nomePulito.toLowerCase())) {
        throw new ProfiloNonValidoError(`Esiste già un profilo con il nome "${nomePulito}".`);
    }

    let idSorgenteSemi = null;
    if (ereditaSemiDa !== undefined && ereditaSemiDa !== null && String(ereditaSemiDa).trim() !== '') {
        const sorgenteSemi = profiloDellAccount(profili, String(ereditaSemiDa).trim());
        idSorgenteSemi = String(sorgenteSemi.id);
    }

    const nuovo = {
        ...profiloDiPartenza({ name: nomePulito, tipo: tipoScelto }),
        ...(emojiPulita ? { emoji: emojiPulita } : {})
    };
    if (profili.some(p => String(p.id) === nuovo.id)) nuovo.id = nanoid(12);

    const esito = await salvaProfili({
        uuid,
        documento,
        profili: [...profili, nuovo],
        activeProfileId: risolviProfiloAttivo({ addonConfig: documento })
    });

    let semiCopiati = 0;
    if (idSorgenteSemi) {
        const { cronologiaDi, scriviBatchCronologia } = require('../library');
        const sorgenteDocs = await cronologiaDi({ userId, profileId: idSorgenteSemi });
        if (Array.isArray(sorgenteDocs) && sorgenteDocs.length > 0) {
            const bulkOps = sorgenteDocs.map(doc => {
                const copy = {
                    ...doc,
                    owner: userId,
                    context: String(nuovo.id),
                    signals: Array.isArray(doc.signals) ? doc.signals.map(s => ({ ...s })) : []
                };
                delete copy._id;
                delete copy.createdAt;
                delete copy.updatedAt;
                return {
                    updateOne: {
                        filter: {
                            owner: userId,
                            context: String(nuovo.id),
                            tmdbId: copy.tmdbId,
                            type: copy.type
                        },
                        update: { $set: copy },
                        upsert: true
                    }
                };
            });
            await scriviBatchCronologia(bulkOps);
            semiCopiati = bulkOps.length;
        }
    }

    return {
        ...esito,
        profilo: vistaProfilo(nuovo),
        duplicatoDa: String(sorgente.id),
        ereditaSemiDa: idSorgenteSemi,
        semiCopiati
    };
}

/**
 * Collega (o sgancia) un profilo YACA a un sotto-profilo Stremio (handoff v6 §3).
 * Il valore è un id opaco del sotto-profilo (`null`/vuoto = sgancio, si torna al Master).
 * Non cambia il manifest: `stremioProfiloId` non entra nell'impronta.
 */
async function impostaProfiloStremio({ userId, profileId, stremioProfiloId } = {}) {
    const { uuid, documento, profili } = await documentoDi(userId);
    const esistente = profiloDellAccount(profili, profileId);
    const valore = stremioProfiloId === undefined || stremioProfiloId === null || String(stremioProfiloId).trim() === ''
        ? null
        : String(stremioProfiloId).trim().slice(0, 64);

    const profiliDopo = profili.map(p => (
        String(p.id) === String(esistente.id) ? { ...p, stremioProfiloId: valore } : p
    ));
    const esito = await salvaProfili({
        uuid,
        documento,
        profili: profiliDopo,
        activeProfileId: risolviProfiloAttivo({ addonConfig: documento })
    });
    const aggiornato = profiliDopo.find(p => String(p.id) === String(esistente.id));
    return { ...esito, profilo: vistaProfilo(aggiornato) };
}

/**
 * Elimina un profilo. L'ultimo non si elimina (400 dichiarato). Se si elimina quello
 * attivo, l'attivo passa al primo rimasto. La storia e il gusto di quel profilo se ne
 * vanno con lui: un profilo che non esiste più non deve lasciare documenti orfani.
 */
async function eliminaProfilo({ userId, profileId } = {}) {
    const { uuid, documento, profili } = await documentoDi(userId);
    const esistente = profiloDellAccount(profili, profileId);

    if (profili.length <= 1) {
        throw new ProfiloNonValidoError("L'ultimo profilo dell'account non si elimina: l'account resterebbe senza profilo.");
    }

    const profiliDopo = profili.filter(p => String(p.id) !== String(esistente.id));
    const attivoPrima = risolviProfiloAttivo({ addonConfig: documento });
    const attivoDopo = String(attivoPrima) === String(esistente.id)
        ? String(profiliDopo[0].id)
        : String(attivoPrima);

    const esito = await salvaProfili({
        uuid,
        documento,
        profili: profiliDopo,
        activeProfileId: attivoDopo
    });

    // Pulizia dei dati del profilo eliminato: nessun documento orfano del modello nuovo.
    try {
        const TasteProfile = require('../models/TasteProfile');
        const WatchHistory = require('../library/models/WatchHistory');
        await TasteProfile.deleteMany({ owner: userId, context: String(esistente.id) });
        await WatchHistory.deleteMany({ owner: userId, context: String(esistente.id) });
        // Cura e home compilata del profilo eliminato sono documenti suoi: nessun orfano.
        const mongoose = require('mongoose');
        if (mongoose.connection && mongoose.connection.readyState === 1) {
            const Cura = require('../cura/models/Cura');
            const HomeCompilata = require('../cura/models/HomeCompilata');
            await Cura.deleteMany({ owner: userId, profilo: String(esistente.id) });
            await HomeCompilata.deleteMany({ owner: userId, profilo: String(esistente.id) });
        }
    } catch (err) {
        console.warn('[Anagrafica] Pulizia dati profilo eliminato fallita:', err.message);
    }

    return { ...esito, profiloEliminato: String(esistente.id) };
}

/**
 * Attiva un profilo: `config.activeProfileId` diventa lui. È l'unico modo di
 * cambiare cosa Stremio serve (un solo addon per account, il profilo attivo decide).
 */
async function attivaProfilo({ userId, profileId } = {}) {
    const { uuid, documento, profili } = await documentoDi(userId);
    const esistente = profiloDellAccount(profili, profileId);

    const esito = await salvaProfili({
        uuid,
        documento,
        profili,
        activeProfileId: String(esistente.id)
    });
    return { ...esito, profilo: vistaProfilo(esistente) };
}

module.exports = {
    NOME_MAX,
    NOMI_TIPI,
    ProfiloNonValidoError,
    ProfiloNonTrovatoError,
    vistaProfilo,
    elencaProfili,
    creaProfilo,
    duplicaProfilo,
    rinominaProfilo,
    cambiaTipoProfilo,
    eliminaProfilo,
    attivaProfilo,
    impostaProfiloStremio
};
