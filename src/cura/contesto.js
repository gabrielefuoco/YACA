/**
 * src/cura/contesto.js
 *
 * Chi è il profilo su cui si sta scrivendo o leggendo.
 *
 * Perché passa dalla porta del profilo (`src/profile`): il profilo è una scatola chiusa per
 * l'API — qui arriva solo un `profileId` — ma la proprietà va verificata SEMPRE contro
 * l'account della sessione. Un `profileId` che non appartiene all'account è 404 `non_trovato`,
 * mai un profilo di qualcun altro. Le leve (anime/kids/isolaSemi) sono uscite del tipo, non
 * campi che la cura possa inventare.
 */
const { profiliDi, contestoDi, risolviProfiloAttivo } = require('../profile');
const { tipoDiProfilo, derivaLeve } = require('../profile/tipo');
const { nonTrovato } = require('./errori');

/**
 * Risolve e verifica il profilo dell'account.
 *
 * @param {{userId: string, profileId?: string|number|null}} params
 * @returns {Promise<{profilo: {id: string, nome: string, tipo: string, attivo: boolean,
 *   grezzo: object, leve: object}, attivoId: string}>}
 */
async function risolviProfiloDiAccount({ userId, profileId } = {}) {
    const profili = await profiliDi(userId);
    const elenco = Array.isArray(profili) ? profili.filter(Boolean) : [];

    // L'attivo dell'account: la porta del profilo lo ricava dal documento di configurazione.
    let attivoId;
    try {
        const contestoAttivo = await contestoDi({ userId });
        attivoId = contestoAttivo?.profileId ? String(contestoAttivo.profileId) : null;
    } catch (_err) {
        attivoId = null;
    }
    if (!attivoId) {
        attivoId = String(risolviProfiloAttivo({ profiles: elenco }) || '');
    }

    let scelto;
    if (profileId !== undefined && profileId !== null && String(profileId).trim() !== '') {
        const richiesto = String(profileId).trim();
        scelto = elenco.find(p => String(p.id) === richiesto) || null;
        if (!scelto) {
            throw nonTrovato(`Profilo non trovato: ${richiesto}.`);
        }
    } else {
        scelto = elenco.find(p => String(p.id) === attivoId) || elenco[0] || null;
    }
    if (!scelto) {
        throw nonTrovato('Profilo non trovato.');
    }

    const id = String(scelto.id);
    const tipo = tipoDiProfilo(scelto);
    const leve = derivaLeve(tipo);
    return {
        attivoId,
        profilo: {
            id,
            nome: scelto.name || scelto.nome || '',
            tipo,
            attivo: id === attivoId,
            grezzo: scelto,
            leve
        }
    };
}

module.exports = { risolviProfiloDiAccount };
