/**
 * UserConfig Manager: Gestisce il caricamento e il salvataggio delle configurazioni utente.
 * 
 * Two-Table Split Architecture:
 *   - UserAccount: Stores secrets (auth credentials, API keys, addonUuid)
 *   - AddonConfig: Stores public Stremio config (profiles, catalogs, DNA, syncStatus)
 * 
 * The join is strictly unidirectional: UserAccount.addonUuid → AddonConfig.uuid.
 * AddonConfig is 100% anonymous — it has NO userId field.
 */

const { nanoid } = require('nanoid');
const AddonConfig = require('./AddonConfig');
const UserAccount = require('./UserAccount');
const { buildManifestFingerprint } = require('../stremio');
const { isTipoValido } = require('../profile/tipo');
const { profiloDiPartenza } = require('../profile/door');
const { mergeArtConfig, normalizeArtConfig } = require('../stremio/artPatterns');
const UserConfig = {
    _decryptApiKeys(apiKeysObj) {
        if (!apiKeysObj) return {};
        // Decryption rimosso: i token sono ora salvati in chiaro
        return { ...apiKeysObj };
    },
    
    /**
     * Salva o aggiorna un utente nel database (Two-Table Split).
     * 
     * Step 1: Upsert UserAccount with auth credentials + API keys.
     * Step 2: Resolve addonUuid from UserAccount.
     * Step 3: Upsert AddonConfig with profiles + config.
     * 
     * Implements Optimistic Concurrency Control (OCC) via configVersion.
     * @param {object} userData - Dati dell'utente da aggiornare
     * @returns {Promise<object>} Merged view of both tables
     */
    async saveUser(userData) {
        const MAX_RETRIES = 3;
        let attempt = 0;

        while (attempt < MAX_RETRIES) {
            try {
                // Cloniamo i dati in ingresso per non inquinare l'oggetto nei tentativi successivi
                const localData = {
                    ...userData,
                    apiKeys: { ...(userData.apiKeys || {}) },
                    config: { ...(userData.config || {}) }
                };

                let targetUserId = localData.userId;

                // 1. Ensure userId exists and is a string
                if (!targetUserId) {
                    targetUserId = nanoid(10);
                } else if (typeof targetUserId !== 'string') {
                    throw new Error("userId non valido");
                }

                // 2. READ EXISTING DATA FROM BOTH TABLES
                const existingAccount = await UserAccount.findOne({ userId: targetUserId });
                const existingAddonUuid = existingAccount?.addonUuid;
                const existingConfig = existingAddonUuid
                    ? await AddonConfig.findOne({ uuid: existingAddonUuid }).lean()
                    : null;

                // Check for OCC conflicts against AddonConfig's configVersion
                if (existingConfig) {
                    if (localData.config?.configVersion && 
                        existingConfig.config?.configVersion && 
                        localData.config.configVersion !== existingConfig.config?.configVersion) {
                        console.warn(`[UserConfig] Concurrency conflict for ${targetUserId}. Incoming: ${localData.config.configVersion}, DB: ${existingConfig.config.configVersion}`);
                        attempt++;
                        if (attempt >= MAX_RETRIES) throw new Error("Conflitto di versione: impossibile salvare le modifiche");
                        continue; 
                    }
                }

                // 3. MERGE DATA & PREPARE UPDATES
                const keysToUnset = new Set();
                if (existingAccount) {
                    const incomingApiKeys = localData.apiKeys || {};
                    const currentApiKeys = existingAccount.apiKeys?.toObject?.() || existingAccount.apiKeys || {};
                    const mergedApiKeys = { ...currentApiKeys };

                    for (const [key, value] of Object.entries(incomingApiKeys)) {
                        if (value === null || value === '') {
                            delete mergedApiKeys[key];
                            keysToUnset.add(key);
                        } else if (value !== undefined) {
                            mergedApiKeys[key] = value;
                        }
                    }
                    localData.apiKeys = mergedApiKeys;
                    if (!localData.email && existingAccount.email) localData.email = existingAccount.email;
                }

                // Prepare finalized profiles list (Synchronized Merge)
                let finalizedProfiles = existingConfig?.profiles || [];
                if (Array.isArray(localData.profiles)) {
                    const existingProfileMap = new Map(
                        (existingConfig?.profiles || []).map(p => [p.id || p._id?.toString(), p])
                    );

                    finalizedProfiles = localData.profiles.map(incoming => {
                        const pId = incoming.id || incoming._id?.toString();
                        const existing = existingProfileMap.get(pId);
                        
                        // If it's a new profile, use as is
                        if (!existing) return incoming;

                        // If it's an existing profile, merge carefully
                        const mergedSettings = { 
                            ...(existing.settings || {}), 
                            ...(incoming.settings || {}) 
                        };
                        
                        // Preserve DNA if missing in incoming payload (server-side only fields)
                        if (existing.settings?.manualDNA?.length && incoming.settings?.manualDNA === undefined) {
                            mergedSettings.manualDNA = existing.settings.manualDNA;
                        }
                        if (existing.settings?.suggestedDNA?.length && incoming.settings?.suggestedDNA === undefined) {
                            mergedSettings.suggestedDNA = existing.settings.suggestedDNA;
                        }

                        // Deduplicate catalogs by ID
                        const mergedCatalogs = incoming.catalogs || existing.catalogs || [];
                        const catalogsMap = new Map();
                        mergedCatalogs.forEach(c => {
                            if (c && c.id) {
                                catalogsMap.set(c.id, c);
                            }
                        });
                        const finalCatalogs = Array.from(catalogsMap.values());

                        // Deduplicate raw_ui_state arrays
                        const mergedRawUi = {
                            ...(existing.raw_ui_state || {}),
                            ...(incoming.raw_ui_state || {})
                        };
                        if (Array.isArray(mergedRawUi.selectedPresets)) {
                            mergedRawUi.selectedPresets = [...new Set(mergedRawUi.selectedPresets)];
                        }
                        if (Array.isArray(mergedRawUi.catalogOrder)) {
                            mergedRawUi.catalogOrder = [...new Set(mergedRawUi.catalogOrder)];
                        }
                        if (Array.isArray(mergedRawUi.libraryOrder)) {
                            mergedRawUi.libraryOrder = [...new Set(mergedRawUi.libraryOrder)];
                        }

                        const mergedProfile = {
                            ...existing, 
                            ...incoming, 
                            catalogs: finalCatalogs,
                            raw_ui_state: mergedRawUi,
                            settings: mergedSettings,
                            // CRITICAL: Always preserve DNA scores (server-calculated)
                            dna: existing.dna || incoming.dna 
                        };

                        // Il tipo si può cambiare (ticket 01 §2), ma resta un valore dei
                        // tre ammessi: un tipo invalido non entra nel documento.
                        if (mergedProfile.tipo !== undefined && !isTipoValido(mergedProfile.tipo)) {
                            if (isTipoValido(existing.tipo)) mergedProfile.tipo = existing.tipo;
                            else delete mergedProfile.tipo;
                        }
                        return mergedProfile;
                    });
                }

                // Merge config and change the public manifest URL only when the
                // persisted manifest inputs actually change. Legacy configs
                // without a fingerprint are compared against their current
                // effective state and receive a baseline on the next save.
                const existingConfigObj = existingConfig?.config || {};
                localData.config = {
                    ...existingConfigObj,
                    ...(localData.config || {})
                };

                const finalizedCustomCatalogs = localData.customCatalogs !== undefined
                    ? localData.customCatalogs
                    : (existingConfig?.customCatalogs || []);
                const nextManifestFingerprint = buildManifestFingerprint({
                    activeProfileId: localData.config.activeProfileId,
                    profiles: finalizedProfiles,
                    customCatalogs: finalizedCustomCatalogs
                });
                const previousManifestFingerprint = typeof existingConfig?.config?.manifestFingerprint === 'string'
                    ? existingConfig.config.manifestFingerprint
                    : (existingConfig
                        ? buildManifestFingerprint({
                            activeProfileId: existingConfig.config?.activeProfileId,
                            profiles: existingConfig.profiles || [],
                            customCatalogs: existingConfig.customCatalogs || []
                        })
                        : null);
                const mustCreateConfigVersion = !existingConfig?.config?.configVersion;
                const manifestChanged = mustCreateConfigVersion
                    || previousManifestFingerprint !== nextManifestFingerprint;

                localData.config.configVersion = manifestChanged
                    ? nanoid(8)
                    : existingConfig.config.configVersion;
                localData.config.manifestFingerprint = nextManifestFingerprint;

                localData.userId = targetUserId;

                // ============================================
                // TABLE A: UserAccount (secrets vault)
                // ============================================
                const accountUpdate = { $set: {} };
                const accountUnset = {};

                if (localData.email) accountUpdate.$set.email = localData.email;

                if (localData.apiKeys) {
                    const keysInDoc = ['stremio', 'tmdb', 'trakt', 'traktRefreshToken', 'traktExpiresAt'];
                    keysInDoc.forEach(k => {
                        if (keysToUnset.has(k)) {
                            accountUnset[`apiKeys.${k}`] = 1;
                        } else {
                            const val = localData.apiKeys[k];
                            if (val !== undefined) {
                                if (k === 'traktExpiresAt') {
                                    accountUpdate.$set[`apiKeys.${k}`] = val ? new Date(val) : null;
                                } else {
                                    // Salvataggio in chiaro
                                    accountUpdate.$set[`apiKeys.${k}`] = val;
                                }
                            }
                        }
                    });
                }

                if (localData.artConfig !== undefined) {
                    const existingArt = existingAccount?.artConfig?.toObject?.() || existingAccount?.artConfig || null;
                    accountUpdate.$set.artConfig = mergeArtConfig(existingArt, localData.artConfig);
                }

                if (Object.keys(accountUnset).length > 0) accountUpdate.$unset = accountUnset;
                if (Object.keys(accountUpdate.$set).length === 0) delete accountUpdate.$set;

                const accountDoc = await UserAccount.findOneAndUpdate(
                    { userId: targetUserId },
                    accountUpdate,
                    { 
                        returnDocument: 'after', 
                        upsert: true,
                        setDefaultsOnInsert: true,
                        runValidators: true
                    }
                );

                if (!accountDoc) throw new Error("Errore creazione UserAccount");

                // ============================================
                // TABLE B: AddonConfig (public, anonymous)
                // ============================================
                const targetUuid = accountDoc.addonUuid;
                const configUpdateOp = { $set: {} };

                // Config fields
                if (localData.config) {
                    for (const [k, v] of Object.entries(localData.config)) {
                        configUpdateOp.$set[`config.${k}`] = v;
                    }
                }

                // Un account nuovo nasce con un profilo «Generale» (ticket 01 §3):
                // l'invariante «almeno un profilo» si applica qui, alla nascita.
                if (finalizedProfiles.length === 0) {
                    const partenza = profiloDiPartenza();
                    finalizedProfiles.push(partenza);
                    if (!localData.config.activeProfileId) {
                        localData.config.activeProfileId = partenza.id;
                        configUpdateOp.$set['config.activeProfileId'] = partenza.id;
                    }
                }

                // Set profiles directly (synchronized)
                configUpdateOp.$set.profiles = finalizedProfiles;
                if (localData.customCatalogs !== undefined) {
                    configUpdateOp.$set.customCatalogs = localData.customCatalogs;
                }

                if (Object.keys(configUpdateOp.$set).length === 0) delete configUpdateOp.$set;

                // OCC query: match version if existing config exists
                const configQuery = { uuid: targetUuid };
                if (existingConfig) {
                    configQuery['config.configVersion'] = existingConfig.config?.configVersion;
                }

                const updatedConfig = await AddonConfig.findOneAndUpdate(
                    configQuery,
                    configUpdateOp,
                    { 
                        returnDocument: 'after', 
                        upsert: !existingConfig,
                        setDefaultsOnInsert: true,
                        runValidators: true
                    }
                );

                if (!updatedConfig && existingConfig) {
                    // Version changed between read and write — retry
                    attempt++;
                    if (attempt >= MAX_RETRIES) throw new Error("Conflitto di versione persistente: impossibile salvare");
                    continue;
                }

                // Return a merged view compatible with the rest of the app
                return this._mergeView(accountDoc, updatedConfig);
            } catch (err) {
                if (attempt >= MAX_RETRIES - 1) {
                    console.error(`[UserConfig] Errore salvataggio definitivo utente ${userData?.userId}:`, err.message);
                    throw err;
                }
                attempt++;
            }
        }
    },

    /**
     * Helper per risolvere la configurazione utente (Stateful).
     * Supports lookup by userId or by addon UUID.
     * Reads public config from AddonConfig and joins API keys from UserAccount.
     * @param {string} handle - userId or addon UUID
     * @returns {Promise<object|null>} Configurazione utente normalizzata
     */
    async resolveUserConfig(handle) {
        if (!handle) return null;

        // Le due query del ramo UUID non dipendono l'una dall'altra (entrambe usano
        // solo `handle`): partono insieme e il ramo si decide a valle, quando i due
        // risultati sono arrivati. Erano due round trip serializzati su due
        // collection diverse: ~90% del tempo di una richiesta.
        const [addonConfig, accountByUuid] = await Promise.all([
            AddonConfig.findOne({ uuid: handle }).lean().catch(() => null),
            UserAccount.findOne({ addonUuid: handle }).lean().catch(() => null)
        ]);

        // UUID-based lookup (AddonConfig table) — stessa precedenza di prima
        if (addonConfig) {
            return this._buildResolvedConfig(accountByUuid, addonConfig);
        }

        // userId-based lookup: parte solo se il ramo UUID non ha risolto. La query
        // su AddonConfig qui non si può anticipare, dipende da account.addonUuid.
        const account = await UserAccount.findOne({ userId: handle }).lean().catch(() => null);
        if (account?.addonUuid) {
            const config = await AddonConfig.findOne({ uuid: account.addonUuid }).lean().catch(() => null);
            return this._buildResolvedConfig(account, config);
        }

        return null;
    },

    /**
     * Builds a normalized config object from UserAccount + AddonConfig.
     * @private
     */
    _buildResolvedConfig(account, addonConfig) {
        const resolvedProfiles = (addonConfig?.profiles || []).map(p => ({
            ...p,
            id: p.id || p._id?.toString()
        }));

        const resolved = {
            userId: account?.userId || null,
            addonUuid: addonConfig?.uuid || account?.addonUuid || null,
            apiKeys: this._decryptApiKeys(account?.apiKeys?.toObject?.() || account?.apiKeys || {}),
            artConfig: account?.artConfig
                ? normalizeArtConfig(account.artConfig?.toObject?.() || account.artConfig)
                : null,
            profiles: resolvedProfiles,
            customCatalogs: addonConfig?.customCatalogs || [],
            activeProfileId: addonConfig?.config?.activeProfileId,
            configVersion: addonConfig?.config?.configVersion,
            // Bookkeeping della cadenza Stremio: senza questi la decisione «è ora di
            // sincronizzare likes/loved?» non ha niente su cui basarsi (8 ore ± jitter).
            lastStremioSync: addonConfig?.config?.lastStremioSync || null,
            nextSyncInterval: typeof addonConfig?.config?.nextSyncInterval === 'number'
                ? addonConfig.config.nextSyncInterval
                : null,
            syncStatus: addonConfig?.syncStatus
        };

        // L'impronta persistita serve a chi scrive i cataloghi per sapere se il manifest
        // cambia davvero (src/profile/cataloghiEsplora.js).
        resolved.manifestFingerprint = addonConfig?.config?.manifestFingerprint || null;
        // Il DNA è dell'account (ticket 02): viaggia col documento risolto, purché sia
        // già stato calcolato. Nessun calcolo in lettura.
        if (addonConfig?.dna) resolved.dna = addonConfig.dna;

        return resolved;
    },

    /**
     * Creates a merged view from both table documents for backwards compatibility.
     * @private
     */
    _mergeView(accountDoc, configDoc) {
        const accountObj = accountDoc?.toObject?.() || accountDoc || {};
        const configObj = configDoc?.toObject?.() || configDoc || {};
        return {
            userId: accountObj.userId,
            email: accountObj.email,
            addonUuid: accountObj.addonUuid,
            apiKeys: this._decryptApiKeys(accountObj.apiKeys || {}),
            artConfig: accountObj.artConfig ? normalizeArtConfig(accountObj.artConfig) : null,
            profiles: configObj.profiles || [],
            customCatalogs: configObj.customCatalogs || [],
            config: configObj.config || {},
            syncStatus: configObj.syncStatus || {}
        };
    }
};

module.exports = UserConfig;
