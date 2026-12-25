const LRUCache = require('../infra/LRUCache');
const redisClient = require('./redisClient');

const NEGATIVE_CACHE_MARKER = '__NULL__';

/**
 * Fattore di estensione TTL in Redis/L1 per il serve-stale su errore (Q12):
 * la voce scaduta dopo `t + ttl` resta conservata fino a `t + ttl * k`,
 * ma viene servita solo quando il fetch fallisce (o produrrebbe un vuoto/null al posto della meta).
 */
const DEFAULT_STALE_FACTOR = 2;

function stripStaleMarker(value) {
    if (!value || typeof value !== 'object' || Array.isArray(value)) return value;
    if (!Object.prototype.hasOwnProperty.call(value, '_stale')) return value;
    const copy = { ...value };
    delete copy._stale;
    return copy;
}

/**
 * Quanto vive in cache una risposta VUOTA (o un `null`).
 *
 * Un catalogo vuoto è quasi sempre uno stato transitorio (fonte esterna giù, DuckDB non ancora
 * caldo, filtro che non trova nulla in questo istante): tenerlo per il TTL normale significa
 * congelare un guasto. Un minuto basta per non martellare la fonte e per far guarire la cache da
 * sola appena i dati tornano.
 *
 * Vale anche per `null`: un produttore che risponde `null` sta dicendo "non ho potuto", non "ho
 * guardato e non c'è". Se lo si memorizza col TTL pieno — che per un catalogo sono 14 giorni — un
 * solo errore congela la chiave per due settimane, ed è esattamente il guasto che questa costante
 * esiste per impedire.
 */
const EMPTY_PAYLOAD_TTL_MS = 60 * 1000;

/**
 * I campi che portano le righe di un payload. Se uno di questi è presente ed è vuoto il payload è
 * vuoto: `metas` (catalogo), `scaffali` (home), `ids` (raccomandazioni), `catalogs` (gruppo hero).
 */
const CAMPI_RIGHE = ['metas', 'scaffali', 'ids', 'items', 'risultati', 'results', 'titles', 'rows'];

/**
 * Vero se il payload è "vuoto" nelle forme che la cache maneggia davvero: array nudo, `null`, un
 * oggetto con un campo-righe vuoto (`metas`, `scaffali`, `ids`, …), o un gruppo hero senza righe.
 */
function ePayloadVuoto(value) {
    if (value === null) return true;
    if (Array.isArray(value)) return value.length === 0;
    if (!value || typeof value !== 'object') return false;
    for (const campo of CAMPI_RIGHE) {
        if (Array.isArray(value[campo])) return value[campo].length === 0;
    }
    // I gruppi hero sono una mappa nome -> righe: è vuoto se non ha righe o se le ha tutte vuote.
    if (value.catalogs && typeof value.catalogs === 'object' && !Array.isArray(value.catalogs)) {
        const righe = Object.values(value.catalogs);
        return righe.length === 0 || righe.every(r => Array.isArray(r) && r.length === 0);
    }
    return false;
}

/**
 * Un solo posto decide quanto vive un payload: se è vuoto (o nullo) si ritenta presto, mai oltre il
 * TTL richiesto. Usato sia da `getOrFetch` sia da `set`, perché chi scrive direttamente non passa
 * dal primo (`scrivi()` dei gruppi hero, degli id di raccomandazione, della meta).
 */
function ttlPerPayload(value, ttlMs, fallbackTtlMs) {
    const base = ttlMs || fallbackTtlMs;
    return ePayloadVuoto(value) ? Math.min(base, EMPTY_PAYLOAD_TTL_MS) : base;
}

class CacheManager {
    static instances = [];

    /**
     * @param {string} namespace
     * @param {object} opts
     * @param {number} opts.ramMax      - Max items in L1 cache
     * @param {number} opts.ramTtlMs    - L1 TTL in ms
     * @param {number} opts.redisTtlMs  - L2 TTL in ms (Redis expiration)
     * @param {number} opts.staleFactor - Multiplier extending Redis/L1 retention for serve-stale on error (default 2)
     */
    constructor(namespace, { ramMax = 200, ramTtlMs = 300000, redisTtlMs, staleFactor = DEFAULT_STALE_FACTOR } = {}) {
        this.namespace = namespace;
        this.ramTtlMs = ramTtlMs;
        this.redisTtlMs = redisTtlMs || 86400000;
        this.staleFactor = Math.max(1, Number(staleFactor) || DEFAULT_STALE_FACTOR);

        // L1: conservazione estesa di staleFactor per il serve-stale su errore;
        // la freschezza resta governata da envelope.t + envelope.ttl.
        const l1RetentionMs = ramTtlMs > 0 ? Math.round(ramTtlMs * this.staleFactor) : 0;
        this.lruFallback = new LRUCache({ max: ramMax, ttl: l1RetentionMs });
        
        // Prevents thundering herd on cache miss
        this.activePromises = new Map();

        // Indice chiavi per utente (invalidazione mirata, es. cambio artConfig Q24)
        this.userKeys = new Map();
        
        CacheManager.instances.push(this);
    }

    _getRedisKey(key) {
        return `${this.namespace}:${key}`;
    }

    _getUserKeysRedisKey(userId) {
        return `${this.namespace}:_user_keys:${userId}`;
    }

    // ─── Public API ───

    async getWithStatus(key, options = {}) {
        const includeStale = Boolean(options && options.includeStale);
        let staleCandidate = undefined;
        let staleCandidateTimestamp = -Infinity;

        const considerStale = (val, ts) => {
            if (!includeStale) return;
            if (val === NEGATIVE_CACHE_MARKER || ePayloadVuoto(val)) return;
            if (ts >= staleCandidateTimestamp) {
                staleCandidate = val;
                staleCandidateTimestamp = ts;
            }
        };

        // 1. Check L1
        const envelope = this.lruFallback.get(key);
        if (envelope !== undefined && envelope !== null) {
            if (typeof envelope === 'object' && 't' in envelope && 'v' in envelope) {
                const age = Date.now() - envelope.t;
                const effectiveRamTtl = envelope.ttl || this.ramTtlMs;
                if (age <= effectiveRamTtl) {
                    const freshVal = envelope.v === NEGATIVE_CACHE_MARKER ? null : stripStaleMarker(envelope.v);
                    return { value: freshVal, status: 'fresh' };
                }
                if (age <= effectiveRamTtl * this.staleFactor) {
                    considerStale(envelope.v, envelope.t);
                }
            } else {
                return { value: envelope === NEGATIVE_CACHE_MARKER ? null : stripStaleMarker(envelope), status: 'fresh' };
            }
        }

        // 2. Check L2 (Redis)
        if (redisClient.isAvailable) {
            try {
                const rawData = await redisClient.get(this._getRedisKey(key));
                if (rawData) {
                    const parsed = JSON.parse(rawData);
                    if (parsed && typeof parsed === 'object' && 't' in parsed && 'v' in parsed) {
                        const originalTimestamp = parsed.t;
                        const age = Date.now() - originalTimestamp;
                        const effectiveTtl = parsed.ttl || this.ramTtlMs;

                        if (age <= effectiveTtl) {
                            this.lruFallback.set(key, parsed);
                            const finalValue = parsed.v === NEGATIVE_CACHE_MARKER ? null : stripStaleMarker(parsed.v);
                            return { value: finalValue, status: 'fresh' };
                        }
                        if (age <= effectiveTtl * this.staleFactor) {
                            this.lruFallback.set(key, parsed);
                            considerStale(parsed.v, originalTimestamp);
                        }
                    }
                }
            } catch (error) {
                console.error(`[CacheManager:${this.namespace}] L2 Redis get error:`, error.message);
            }
        }

        if (includeStale && staleCandidate !== undefined) {
            return { value: undefined, status: 'miss', staleValue: stripStaleMarker(staleCandidate) };
        }
        return { value: undefined, status: 'miss' };
    }

    async get(key) {
        const { value } = await this.getWithStatus(key);
        return value;
    }

    async getOrFetch(key, fetchFn, ttlMs = null) {
        const { value, status, staleValue } = await this.getWithStatus(key, { includeStale: true });
        
        if (status === 'fresh') {
            return value;
        }

        if (this.activePromises.has(key)) {
            return this.activePromises.get(key);
        }

        const fetchPromise = (async () => {
            try {
                const fresh = await fetchFn();
                if (fresh !== undefined) {
                    // Un risultato VUOTO non è una verità: è quasi sempre un guasto transitorio
                    // (DuckDB non ancora caldo, fonte esterna a zero, token scaduto). Memorizzarlo
                    // col TTL normale lo congela — e siccome ogni richiesta lo riscrive, la cache
                    // resta vuota anche dopo il ritorno dei dati: è successo davvero, con 19 cataloghi
                    // vuoti in cache fino a 14 giorni. Vuoto = TTL corto, non zero: la fonte si
                    // ritenta, ma non a ogni singola richiesta.
                    const ttlDaUsare = ttlPerPayload(fresh, ttlMs, this.redisTtlMs);
                    await this.set(key, fresh, ttlDaUsare);
                }
                return fresh;
            } catch (err) {
                if (staleValue !== undefined) {
                    console.warn(`[CacheManager:${this.namespace}] fetch failed for ${key}, serving stale copy:`, err.message);
                    return stripStaleMarker(staleValue);
                }
                console.error(`[CacheManager:${this.namespace}] fetch failed for ${key}:`, err.message);
                throw err;
            } finally {
                this.activePromises.delete(key);
            }
        })();

        this.activePromises.set(key, fetchPromise);
        return fetchPromise;
    }

    /**
     * Scrive una voce.
     *
     * Il TTL di un payload vuoto lo decide `ttlPerPayload` anche qui, non solo in `getOrFetch`: chi
     * chiama `set` direttamente (via `scrivi()`) scriveva un gruppo vuoto col TTL pieno — 7 giorni
     * di home vuota per un guasto di un istante.
     *
     * `opzioni.conservaNegativo` è l'uscita esplicita per un negativo LUNGO e voluto: le cache
     * anti-budget del client TMDB, dove "questo titolo non c'è" è una risposta pagata, non un guasto.
     */
    async set(key, value, ttlMs = null, opzioni = {}) {
        if (!key) return;

        const effectiveTtl = opzioni.conservaNegativo
            ? (ttlMs || this.redisTtlMs)
            : ttlPerPayload(value, ttlMs, this.redisTtlMs);
        const storageValue = value === null ? NEGATIVE_CACHE_MARKER : value;
        const envelope = { v: storageValue, t: Date.now(), ttl: effectiveTtl };

        // 1. L1 (RAM)
        this.lruFallback.set(key, envelope);

        // 2. L2 (Redis)
        if (redisClient.isAvailable) {
            try {
                const jitter = effectiveTtl * 0.05 * (Math.random() * 2 - 1);
                const jitteredTtl = Math.max(0, effectiveTtl + jitter);
                const isStaleEligible = value !== null && !opzioni.conservaNegativo && !ePayloadVuoto(value);
                const expireMs = Math.round(isStaleEligible ? jitteredTtl * this.staleFactor : jitteredTtl);

                await redisClient.set(
                    this._getRedisKey(key),
                    JSON.stringify(envelope),
                    'PX',
                    expireMs
                );
            } catch (err) {
                console.error(`[CacheManager:${this.namespace}] Redis set error:`, err.message);
            }
        }
    }

    async delete(key) {
        this.lruFallback.delete(key);
        if (redisClient.isAvailable) {
            try {
                await redisClient.del(this._getRedisKey(key));
            } catch (error) {
                console.error(`[CacheManager:${this.namespace}] Redis delete error:`, error.message);
            }
        }
    }

    async trackKeyForUser(userId, key, ttlMs = null) {
        if (!userId || !key) return;
        const uid = String(userId);
        let keysSet = this.userKeys.get(uid);
        if (!keysSet) {
            keysSet = new Set();
            this.userKeys.set(uid, keysSet);
        }
        keysSet.add(key);

        if (redisClient.isAvailable && typeof redisClient.sadd === 'function') {
            try {
                const indexKey = this._getUserKeysRedisKey(uid);
                await redisClient.sadd(indexKey, key);
                if (typeof redisClient.expire === 'function') {
                    const baseTtl = ttlMs || this.redisTtlMs;
                    const expireSec = Math.max(1, Math.ceil((baseTtl * this.staleFactor) / 1000));
                    await redisClient.expire(indexKey, expireSec);
                }
            } catch (error) {
                console.error(`[CacheManager:${this.namespace}] Redis trackKeyForUser error:`, error.message);
            }
        }
    }

    async invalidateUserKeys(userId) {
        if (!userId) return 0;
        const uid = String(userId);
        const keysToDelete = new Set(this.userKeys.get(uid) || []);
        this.userKeys.delete(uid);

        const indexKey = this._getUserKeysRedisKey(uid);
        if (redisClient.isAvailable && typeof redisClient.smembers === 'function') {
            try {
                const redisKeys = await redisClient.smembers(indexKey);
                if (Array.isArray(redisKeys)) {
                    for (const k of redisKeys) {
                        if (k) keysToDelete.add(k);
                    }
                }
                await redisClient.del(indexKey);
            } catch (error) {
                console.error(`[CacheManager:${this.namespace}] Redis invalidateUserKeys error:`, error.message);
            }
        }

        for (const k of keysToDelete) {
            await this.delete(k);
        }
        return keysToDelete.size;
    }

    async clear() {
        this.lruFallback.clear();
        this.userKeys.clear();
        if (redisClient.isAvailable) {
            try {
                const keys = await redisClient.keys(`${this.namespace}:*`);
                if (keys.length > 0) {
                    await redisClient.del(keys);
                }
            } catch (error) {
                console.error(`[CacheManager:${this.namespace}] Redis clear error:`, error.message);
            }
        }
    }

    async getStats() {
        let l2Count;
        if (redisClient.isAvailable) {
            try {
                const keys = await redisClient.keys(`${this.namespace}:*`);
                l2Count = keys.length;
            } catch (e) {
                l2Count = 'error';
            }
        } else {
            l2Count = 'offline';
        }

        return {
            namespace: this.namespace,
            l1Count: this.lruFallback.size,
            l2Count
        };
    }

    static async getAllStats() {
        return Promise.all(CacheManager.instances.map(instance => instance.getStats()));
    }
}

module.exports = CacheManager;
