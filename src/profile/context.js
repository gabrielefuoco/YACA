/**
 * src/profile/context.js
 *
 * Resolver del contesto unico del profilo (Ticket 21).
 *
 * Produce l'oggetto di contesto che scende a tutti i consumatori:
 * { userId, profileId, addonUuid, selettoriEffettivi, kidsMode, slider }
 *
 * Risolve i selettori al bordo della richiesta in modo che pool, catalogHandler
 * e cache ricevano la medesima istanza senza divergenze per costruzione.
 */

const { accountDi, accountPerAddonUuid } = require('../configurazione');
const { profiloDi, risolviProfiloAttivo, opzioniGrafo } = require('./door');
const { tipoDiProfilo, derivaLeve, selettoriDaLeve } = require('./tipo');

/**
 * Risolve il contesto completo del profilo.
 *
 * @param {{
 *   userId?: string|null,
 *   profileId?: string|null,
 *   addonUuid?: string|null,
 *   richiesta?: object|null,
 *   user?: object|null
 * }} input
 * @returns {Promise<{
 *   userId: string|null,
 *   profileId: string,
 *   addonUuid: string|null,
 *   selettoriEffettivi: object,
 *   kidsMode: boolean,
 *   slider: object
 * }>}
 */
async function contestoDi(input = {}) {
    const { userId, profileId, addonUuid, richiesta, user } = input || {};

    let resolvedUserId = userId || user?.userId || null;
    let resolvedAddonUuid = addonUuid || user?.addonUuid || null;

    if (!resolvedAddonUuid && resolvedUserId) {
        try {
            const account = await accountDi(resolvedUserId);
            if (account?.addonUuid) {
                resolvedAddonUuid = account.addonUuid;
            }
        } catch (_err) {}
    } else if (!resolvedUserId && resolvedAddonUuid) {
        try {
            const account = await accountPerAddonUuid(resolvedAddonUuid);
            if (account?.userId) {
                resolvedUserId = account.userId;
            }
        } catch (_err) {}
    }

    // Lettura del profilo grezzo
    const rawProfile = await profiloDi({
        userId: resolvedUserId,
        profileId: profileId || undefined,
        addonUuid: resolvedAddonUuid
    });

    const resolvedProfileId = (profileId && String(profileId).trim())
        || rawProfile?.id
        || risolviProfiloAttivo({ userId: resolvedUserId, addonUuid: resolvedAddonUuid });

    // Le leve NON si leggono dalle impostazioni del profilo: sono uscite del `tipo`
    // (`derivaLeve`). La richiesta non può sovrascriverle (un `kidsMode` di query sarebbe
    // una seconda fonte di verità).
    const tipo = tipoDiProfilo(rawProfile);
    const leve = derivaLeve(tipo);
    const kidsMode = Boolean(leve.kids);

    const onlyIta = Boolean(
        richiesta?.onlyIta !== undefined ? richiesta.onlyIta : rawProfile?.settings?.onlyIta
    );

    // Calcolo slider del motore: la richiesta (anteprima) resta sovrana, poi i cursori
    // del profilo.
    const slider = (richiesta?.sliders || richiesta?.slider)
        || opzioniGrafo(rawProfile);

    // Calcolo dei selettori effettivi: proiezione delle leve del tipo
    const resolvedSelectors = selettoriDaLeve(leve);

    return {
        userId: resolvedUserId,
        profileId: resolvedProfileId,
        addonUuid: resolvedAddonUuid,
        tipo,
        leve,
        // Un tipo che isola i semi (bambini) non legge la libreria dell'account (ticket 03).
        isolaSemi: Boolean(leve.isolaSemi),
        selettoriEffettivi: resolvedSelectors,
        kidsMode,
        ...(richiesta?.onlyIta !== undefined || onlyIta ? { onlyIta } : {}),
        // UN nome solo in uscita (`sliders`): l'alias `slider` resta accettato IN INGRESSO, ma
        // esporne due in uscita significa lasciare al chiamante la scelta di quale leggere.
        sliders: slider
    };
}

const LEGACY_HERO_IDS = new Set([
    'yaca_mondi_movies', 'yaca_mondi_series',
    'yaca_passo_fuori_movies', 'yaca_passo_fuori_series',
    'yaca_uscite_nuove_movies', 'yaca_uscite_nuove_series',
    'yaca_nicchia_di_qualita_movies', 'yaca_nicchia_di_qualita_series',
    'yaca_classici_movies', 'yaca_classici_series',
    'yaca_ultime_visioni_movies', 'yaca_ultime_visioni_series',
    'yaca_punti_incontro_movies', 'yaca_punti_incontro_series',
    'yaca_micro_cluster_1_movies', 'yaca_micro_cluster_1_series',
    'yaca_micro_cluster_2_movies', 'yaca_micro_cluster_2_series',
    'yaca_micro_cluster_3_movies', 'yaca_micro_cluster_3_series'
]);

/**
 * Filtra silenziosamente i dieci ID hero legacy da un array selectedPresets (Task 6).
 * Se il profilo contiene solo vecchi ID, non va in crash e non resuscita i ruoli legacy.
 */
function ignoraPresetLegacy(presets) {
    if (!Array.isArray(presets)) return [];
    return presets.filter(id => typeof id === 'string' && !LEGACY_HERO_IDS.has(id));
}

module.exports = {
    contestoDi,
    risolviContesto: contestoDi,
    ignoraPresetLegacy,
    LEGACY_HERO_IDS
};
