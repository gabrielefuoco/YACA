const UserConfig = require('../../models/UserConfig');
const { validateAuth, validateKeys, sanitizeCustomCatalogs } = require('./validators');
const { normalizeArtConfig } = require('../../stremio/artPatterns');
const cache = require('../../cache');
// La validazione di DOMINIO delle definizioni di catalogo (decisione 23: il catalogo possiede
// tipo + validazione + derivazioni). Fino al 18/10/2026 esisteva e non la chiamava nessuno: una
// definizione con un filtro che la fonte non sa servire veniva accettata e falliva DOPO, al
// servire — dove nessuno la collegava alla causa (rilievo del ticket 27). Ora si rifiuta al
// salvataggio, con gli errori che l'utente può leggere. Si applica ai cataloghi DELL'UTENTE:
// quelli derivati dai preset parlano la lingua SQL nativa, non il vocabolario dell'API.
const { validateCatalogDefinition } = require('../../catalog');

/**
 * Valida le definizioni di catalogo scritte dall'utente e solleva un 400 con gli errori.
 *
 * @param {Array} definizioni
 * @throws {Error} con `status: 400` e `errors` (ogni errore porta il catalogo a cui appartiene)
 */
function validaDefinizioniCatalogo(definizioni) {
    const errori = [];
    for (const def of (Array.isArray(definizioni) ? definizioni : [])) {
        if (!def || typeof def !== 'object') continue;
        const esito = validateCatalogDefinition(def);
        if (!esito.valid) {
            for (const e of esito.errors) errori.push({ ...e, catalogo: def.id });
        }
    }
    if (errori.length > 0) {
        const err = new Error(
            `Definizione di catalogo non valida: ${errori.map(e => `${e.catalogo || '?'} — ${e.message}`).join(' | ')}`
        );
        err.status = 400;
        err.errors = errori;
        throw err;
    }
}
const { processProfiles } = require('./profileProcessor');
const { profiloDiPartenza } = require('../../profile/door');
const { updateStremioAddonCollection } = require('../../stremio');
const { getHeroUiGroups } = require('../../catalog/registry');

/**
 * Sceglie il profilo attivo da salvare.
 *
 * Se il profilo richiesto dal client non esiste più (id rigenerati, stato locale vecchio,
 * payload parziale) si conserva il profilo attivo già salvato, purché ancora valido: il
 * ritorno a `global` è l'ultima risorsa. Un fallback a `global` troppo aggressivo ha già
 * azzerato il profilo attivo di un utente reale, facendogli sparire i cataloghi da Stremio.
 */
const { resolveActiveProfileId } = require('../../profile');

module.exports = async (req, res) => {
    try {
        validateAuth(req);

        const { activeProfileId, profiles: bodyProfiles, customCatalogs } = req.body;
        const userId = req.user.userId;

        // Read existing data from both tables via resolveUserConfig
        const existingUser = await UserConfig.resolveUserConfig(userId);

        const warnings = [];
        const {
            effectiveTmdbKey, // not used directly here but validated
            traktToken,
            traktRefreshToken,
            traktExpiresAt,
            stremioAuthKey,
            stremioEmail
        } = validateKeys(req.body, existingUser, warnings);

        let parsedProfiles = undefined;

        // Process profiles only if provided
        if (req.body.profiles || req.body.selectedPresets || req.body.prompts) {
            let inputProfiles = Array.isArray(bodyProfiles) ? bodyProfiles : [];
            if (inputProfiles.length === 0) {
                // Salvataggio rapido di soli preset: si applica al profilo ATTIVO (o a uno di
                // partenza se l'account non ne ha ancora). L'id speciale global non esiste più.
                const esistenti = existingUser?.profiles || [];
                const attivoId = existingUser?.activeProfileId || existingUser?.config?.activeProfileId;
                const attivo = esistenti.find(p => p && String(p.id) === String(attivoId)) || esistenti[0] || null;
                const base = attivo || profiloDiPartenza();
                inputProfiles = [{
                    ...base,
                    id: base.id,
                    name: base.name || 'Generale',
                    tipo: base.tipo,
                    selectedPresets: req.body.selectedPresets || base.raw_ui_state?.selectedPresets || [],
                    existingCatalogs: [],
                    newPrompts: req.body.prompts || []
                }];
            }

            parsedProfiles = await processProfiles(inputProfiles, userId, warnings, effectiveTmdbKey);
        }

        // Se il profilo attivo inviato dal client non esiste più, si conserva quello già salvato.
        // Quando il payload non porta i profili (attivazione rapida dal dashboard) la validazione
        // usa quelli già salvati: senza, l'id richiesto verrebbe scartato e l'attivazione persa.
        const profilesForValidation = parsedProfiles !== undefined ? parsedProfiles : (existingUser?.profiles || []);
        const previousActiveProfileId = existingUser?.config?.activeProfileId || existingUser?.activeProfileId;
        const finalActiveProfileId = resolveActiveProfileId({
            requested: activeProfileId,
            profiles: profilesForValidation,
            previous: previousActiveProfileId
        });



        const updateData = {
            userId,
            config: {
                activeProfileId: finalActiveProfileId
            }
        };

        // Prepare API Keys for update using VALIDATED values from validateKeys(),
        // NOT raw req.body values. This prevents empty strings from overwriting
        // valid tokens stored in the DB (Bug 1.1: Token Invalidation).
        const apiKeys = {};
        let hasApiKeys = false;

        // Map validated key names to DB field names
        const validatedKeyMap = {
            effectiveTmdbKey: 'tmdb',
            traktToken: 'trakt',
            traktRefreshToken: 'traktRefreshToken',
            traktExpiresAt: 'traktExpiresAt',
            stremioAuthKey: 'stremio'
        };

        // Only include keys that were explicitly provided in the request body
        // and have a non-empty validated value. Ignore empty/undefined values
        // to prevent accidental overwrite of existing DB tokens.
        const validatedValues = { effectiveTmdbKey, traktToken, traktRefreshToken, traktExpiresAt, stremioAuthKey };
        for (const [validatedName, dbKey] of Object.entries(validatedKeyMap)) {
            const value = validatedValues[validatedName];
            if (value !== undefined && value !== null && value !== '') {
                apiKeys[dbKey] = value;
                hasApiKeys = true;
            }
        }

        if (hasApiKeys) updateData.apiKeys = apiKeys;
        if (req.body.artConfig !== undefined && req.body.artConfig !== null && typeof req.body.artConfig === 'object') {
            updateData.artConfig = normalizeArtConfig(req.body.artConfig);
        }
        if (parsedProfiles !== undefined) updateData.profiles = parsedProfiles;
        if (customCatalogs !== undefined) {
            validaDefinizioniCatalogo(customCatalogs);
            updateData.customCatalogs = sanitizeCustomCatalogs(customCatalogs);
        }
        if (stremioEmail) updateData.email = stremioEmail;

        // saveUser now handles both UserAccount + AddonConfig (Two-Table Split)
        const userDoc = await UserConfig.saveUser(updateData);

        // Q24: salvare una config arte diversa invalida le pagine di catalogo in cache dell'account
        // senza inserire hash dei pattern nella chiave di cache.
        if (updateData.artConfig !== undefined) {
            const prevArt = JSON.stringify(normalizeArtConfig(existingUser?.artConfig));
            const nextArt = JSON.stringify(normalizeArtConfig(userDoc?.artConfig || updateData.artConfig));
            if (prevArt !== nextArt && typeof cache.invalidaCataloghiUtente === 'function') {
                try {
                    await cache.invalidaCataloghiUtente(userDoc.userId);
                } catch (invErr) {
                    console.error('[Configure] Errore invalidazione cache cataloghi utente:', invErr.message);
                }
            }
        }

        // UserList cleanup removed because UserList model is deleted

        const hostUrl = req.context?.hostUrl || `${req.protocol}://${req.get('host')}`;
        const manifestUrl = `${hostUrl}/${userDoc.userId}/${userDoc.config?.configVersion}/manifest.json`;
        const manifestChanged = existingUser?.configVersion !== userDoc.config?.configVersion;

        // A new URL is required for Stremio to discard its cached manifest.
        // Avoid a pointless collection update when the save changed no manifest input —
        // tranne quando il client chiede esplicitamente di (re)installare l'addon
        // (campo `manifestUrl` nella richiesta: «Installa in Stremio»): la chiave Stremio
        // vive solo sul server (HttpOnly), quindi l'aggiornamento usa quella salvata.
        const installaRichiesta = typeof req.body?.manifestUrl === 'string' && req.body.manifestUrl.length > 0;
        const aggiornaAddon = Boolean(userDoc.apiKeys?.stremio) && (manifestChanged || installaRichiesta);
        if (aggiornaAddon) {
            updateStremioAddonCollection(userDoc.apiKeys.stremio, manifestUrl)
                .catch((syncError) => {
                    console.error('Errore aggiornamento addon Stremio:', syncError.message);
                });
        }

        res.json({
            success: true,
            userId: userDoc.userId,
            manifestUrl,
            configVersion: userDoc.config?.configVersion,
            apiKeys: userDoc.apiKeys, // Return keys for frontend state sync
            artConfig: userDoc.artConfig || null,
            warnings,
            heroCatalogs: getHeroUiGroups(),
            message: aggiornaAddon
                ? "Configurazione salvata. Stremio aggiornato."
                : "Configurazione salvata."
        });

    } catch (err) {
        if (err.status) {
            return res.status(err.status).json({ error: err.message });
        }
        console.error("Errore salvataggio config:", err);
        res.status(500).json({ error: "Errore interno durante il salvataggio." });
    }
};

// Esportata per i test di regressione sulla scelta del profilo attivo.
module.exports.resolveActiveProfileId = resolveActiveProfileId;
