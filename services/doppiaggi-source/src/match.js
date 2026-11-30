/**
 * match.js
 * Riconciliazione dei titoli di Antonio Genna con il catalogo YACA.
 *
 * Scala di match (secondo ricerche/scala-di-match.md §8):
 * - true se il titolo normalizzato ha UN SOLO candidato nel catalogo;
 * - true se l'anno esatto ne lascia UNO fra gli omonimi;
 * - true se la zona->tipo ne lascia UNO fra gli omonimi;
 * - fuzzy stretto per voci senza candidato (contenimento di token A⊆B o B⊆A,
 *   e se il token in comune è uno solo deve avere df <= 3; altrimenti scartato come rumore);
 * - altrimenti null (indecisione da omonimia: la scheda non si attribuisce, null su tutti i candidati);
 * - I record del catalogo che nessuna voce tocca restano false.
 */

const fs = require('fs');
const path = require('path');
const readline = require('readline');
const { normBase } = require('./parse');

const STOPWORDS = new Set([
    'il', 'lo', 'la', 'i', 'gli', 'le', 'un', 'uno', 'una', 'l',
    'the', 'a', 'an',
    'di', 'del', 'dello', 'della', 'dei', 'degli', 'delle', 'da', 'dal', 'dalla',
    'in', 'nel', 'nella', 'con', 'su', 'per', 'tra', 'fra',
    'e', 'ed', 'o',
    'al', 'allo', 'alla', 'ai', 'agli', 'alle',
    'of', 'on', 'to', 'and', 'or',
    'el', 'los', 'las', 'de', 'du', 'des', 'les'
]);

/**
 * Estrae i token significativi per il fuzzy containment.
 * Conserva anche le cifre singole (es. "2", "3", "0", "9") per non perdere i sequel numerati.
 * @param {string} key 
 * @returns {string[]}
 */
function extractTokens(key) {
    if (!key) return [];
    return key.split(' ').filter((t) => t && (t.length > 1 || /^\d$/.test(t)) && !STOPWORDS.has(t));
}

/**
 * Estrae la chiave del titolo principale prima di un sottotitolo (" - ", " – ", " — ", ": ").
 * @param {string} title
 * @returns {string}
 */
function getMainTitleKey(title) {
    if (!title) return '';
    const m = String(title).match(/^(.+?)(?:\s+[-–—]\s+|:\s+)(.+)$/);
    if (!m) return '';
    const sub = m[2].trim();
    if (/^(?:part|parte|vol|volume|season|stagione|ep|episodio|chapter|capitolo)\s*(?:\d+|[ivx]+)\b/i.test(sub) || /^\d+\b/.test(sub)) {
        return '';
    }
    return normBase(m[1]);
}

/**
 * Verifica se il campo genres TMDB (JSON string o array) contiene il genere Animazione (id 16).
 * @param {string|Array|null|undefined} genres
 * @returns {boolean|undefined}
 */
function parseIsAnim(genres) {
    if (genres === undefined || genres === null || genres === '') return undefined;
    if (Array.isArray(genres)) {
        return genres.some((g) => Number(g && g.id) === 16);
    }
    return /"id"\s*:\s*16\b/.test(String(genres));
}

/**
 * Estrae i nomi normalizzati dei registi da stringa AG o campo TMDB (JSON o testo).
 * @param {string} raw
 * @returns {string[]}
 */
function parseDirectorNames(raw) {
    if (!raw) return [];
    const s = String(raw).trim();
    if (!s) return [];
    if (s.startsWith('[')) {
        try {
            const arr = JSON.parse(s);
            if (Array.isArray(arr)) {
                return arr.map((x) => normBase(x && (x.name || x))).filter(Boolean);
            }
        } catch (_) {}
    }
    return s
        .split(/(?:,|\s+e\s+|\s+and\s+|\s*&\s*)/i)
        .map((part) => normBase(part))
        .filter(Boolean);
}

/**
 * Confronta i registi estratti da AG con quelli del candidato TMDB a livello di cognome/nome intero
 * (evitando sottostringhe o match sul solo nome proprio come "john" o "luca" in "lucas").
 * @param {string} agDirectors
 * @param {string} recDirectors
 * @returns {boolean}
 */
function directorsMatch(agDirectors, recDirectors) {
    const agNames = parseDirectorNames(agDirectors);
    const recNames = parseDirectorNames(recDirectors);
    if (agNames.length === 0 || recNames.length === 0) return false;

    for (const a of agNames) {
        const aToks = a.split(' ').filter(Boolean);
        for (const r of recNames) {
            if (a === r) return true;
            const rToks = r.split(' ').filter(Boolean);
            if (aToks.length >= 2 && rToks.length >= 2) {
                const aLast = aToks[aToks.length - 1];
                const rLast = rToks[rToks.length - 1];
                if (aLast.length >= 3 && aLast === rLast && aToks[0][0] === rToks[0][0]) {
                    return true;
                }
            } else if ((aToks.length === 1 && aToks[0].length >= 4 && rToks.includes(aToks[0]))
                || (rToks.length === 1 && rToks[0].length >= 4 && aToks.includes(rToks[0]))) {
                return true;
            }
        }
    }
    return false;
}

/**
 * Verifica se un qualificatore generico fra parentesi (es. "disney", "komasa 2025")
 * trova riscontro a parola intera in `companies`, `directors` o `year` del candidato.
 * @param {string} hint
 * @param {object} cand
 * @returns {boolean}
 */
function qualifierMatchesCandidate(hint, cand) {
    if (!hint || !cand) return false;
    const toks = hint.split(' ').filter((t) => t.length >= 3);
    if (toks.length === 0) return false;

    const hayParts = [];
    if (cand.companies) {
        try {
            const arr = cand.companies.startsWith('[') ? JSON.parse(cand.companies) : null;
            if (Array.isArray(arr)) {
                for (const c of arr) {
                    const name = normBase(c && c.name);
                    if (name) hayParts.push(name);
                }
            } else {
                hayParts.push(normBase(cand.companies));
            }
        } catch (_) {
            hayParts.push(normBase(cand.companies));
        }
    }
    if (cand.directors) {
        hayParts.push(...parseDirectorNames(cand.directors));
    }
    if (cand.year) {
        hayParts.push(String(cand.year));
    }

    const hayTokens = new Set(hayParts.join(' ').split(' ').filter(Boolean));
    return toks.every((t) => hayTokens.has(t));
}

/**
 * Verifica il contenimento stretto di token (A⊆B o B⊆A).
 * Se c'è un solo token condiviso, deve essere raro (df <= 3).
 * @param {string[]} cardToks 
 * @param {string[]} recToks 
 * @param {function(string): number} dfFn 
 * @returns {boolean}
 */
function isStrictContainment(cardToks, recToks, dfFn) {
    if (!cardToks.length || !recToks.length) return false;

    const setA = new Set(cardToks);
    const setB = new Set(recToks);

    const inter = [...setA].filter((t) => setB.has(t));
    if (inter.length === 0) return false;

    const aInB = [...setA].every((t) => setB.has(t));
    const bInA = [...setB].every((t) => setA.has(t));
    if (!aInB && !bInA) return false;

    // Se ci sono 2 o più token condivisi, il contenimento è solido
    if (inter.length >= 2) return true;

    // Se c'è un solo token in comune, deve essere raro (df <= 3) per evitare falsi positivi
    const minDf = Math.min(...inter.map((t) => dfFn(t)));
    return minDf <= 3;
}

/**
 * Disambigua fra candidati omonimi per anno.
 * Priorità assoluta ad anno esatto; tolleranza ±1 anno ammessa solo se il tipo coincide,
 * c'è un solo candidato a distanza 1 e nessun candidato a distanza 2-4 anni.
 * @param {Array<object>} candidates 
 * @param {number|null} agYear 
 * @param {string} agType 
 * @returns {{ hit: object, reason: string } | null}
 */
function resolveByYearWithMargin(candidates, agYear, agType) {
    if (!Array.isArray(candidates) || candidates.length === 0 || agYear === null || agYear === undefined) {
        return null;
    }
    const numYear = typeof agYear === 'number' ? agYear : parseInt(agYear, 10);
    if (isNaN(numYear)) return null;

    // 1. Anno esatto (priorità assoluta)
    const exact = candidates.filter((c) => c.year === numYear);
    if (exact.length === 1) return { hit: exact[0], reason: 'R2_exact_year' };
    if (exact.length > 1) {
        const exactByType = exact.filter((c) => c.type === agType);
        if (exactByType.length === 1) return { hit: exactByType[0], reason: 'R2_exact_year_and_type' };
        return null;
    }

    // 2. Tolleranza ±1 anno solo se il tipo coincide e non c'è nessun candidato a distanza 2-4 anni
    const sameType = agType
        ? candidates.filter((c) => c.type === agType && typeof c.year === 'number' && !isNaN(c.year))
        : candidates.filter((c) => typeof c.year === 'number' && !isNaN(c.year));
    const near = sameType.filter((c) => Math.abs(c.year - numYear) === 1);
    const othersNear = sameType.filter((c) => {
        const dist = Math.abs(c.year - numYear);
        return dist >= 2 && dist <= 4;
    });

    if (near.length === 1 && othersNear.length === 0) {
        return { hit: near[0], reason: 'R2_year_margin_1yr' };
    }
    return null;
}

/**
 * Costruisce un record normalizzato di catalogo a partire da un oggetto TMDB grezzo.
 * @param {object} o
 * @param {'movie'|'series'} type
 * @returns {object|null}
 */
function buildCatalogRecord(o, type) {
    if (!o || o.id === undefined || o.id === null) return null;
    const title = type === 'movie' ? o.title : o.name;
    if (!title) return null;

    const dateStr = type === 'movie' ? o.release_date : o.first_air_date;
    const year = dateStr ? parseInt(String(dateStr).slice(0, 4), 10) : null;
    const key = normBase(title);
    const isAnim = parseIsAnim(o.genres);

    return {
        id: `tmdb:${type === 'movie' ? 'movie' : 'tv'}:${o.id}`,
        numId: Number(o.id),
        type,
        title,
        original_language: o.original_language || null,
        year: isNaN(year) ? null : year,
        key,
        mainKey: getMainTitleKey(title),
        toks: extractTokens(key),
        isAnim,
        directors: o.directors ? String(o.directors) : '',
        companies: o.production_companies ? String(o.production_companies).toLowerCase() : ''
    };
}

/**
 * Carica e normalizza i record di catalogo da file JSONL (stream per efficienza memoria).
 * Conserva eventuali originali italiani (`original_language === 'it'`) anche se il titolo è non latino.
 * @param {string} moviesPath 
 * @param {string} tvPath 
 * @param {number} [limit] 
 * @returns {Promise<Array<object>>}
 */
async function loadCatalogFromJsonl(moviesPath, tvPath, limit = null) {
    const records = [];

    async function processFile(filePath, type) {
        if (!filePath || !fs.existsSync(filePath)) return;
        const fileStream = fs.createReadStream(filePath);
        const rl = readline.createInterface({
            input: fileStream,
            crlfDelay: Infinity
        });

        for await (const line of rl) {
            if (limit && records.length >= limit) break;
            const trimmed = line.trim();
            if (!trimmed) continue;

            try {
                const o = JSON.parse(trimmed);
                const rec = buildCatalogRecord(o, type);
                if (!rec) continue;
                if (!rec.key && rec.original_language !== 'it') continue;
                records.push(rec);
            } catch (_) {
                // ignora riga corrotta
            }
        }
    }

    if (moviesPath) await processFile(moviesPath, 'movie');
    if (tvPath) await processFile(tvPath, 'series');

    return records;
}

/**
 * Risolve il modulo `duckdb` dal repo principale se disponibile (usato solo in dev quando i JSONL mancano).
 */
function tryRequireDuckdb() {
    const candidates = ['duckdb', path.resolve(__dirname, '../../../node_modules/duckdb')];
    for (const cand of candidates) {
        try {
            return require(cand);
        } catch (_) {}
    }
    return null;
}

/**
 * Carica il catalogo da Parquet (`movies.parquet` / `tv.parquet`) o `catalog.duckdb` quando i JSONL mancano.
 * @param {string} dataDir
 * @param {number|null} [limit=null]
 * @returns {Promise<Array<object>>}
 */
async function loadCatalogFromParquet(dataDir, limit = null) {
    const duckdb = tryRequireDuckdb();
    if (!duckdb || !dataDir) return [];

    const moviesParquet = path.join(dataDir, 'movies.parquet');
    const tvParquet = path.join(dataDir, 'tv.parquet');
    const duckdbPath = path.join(dataDir, 'catalog.duckdb');
    const hasParquet = fs.existsSync(moviesParquet) || fs.existsSync(tvParquet);
    if (!hasParquet && !fs.existsSync(duckdbPath)) return [];

    const sqlPath = (p) => `'${p.replace(/\\/g, '/').replace(/'/g, "''")}'`;
    const dbFile = hasParquet ? ':memory:' : duckdbPath;

    return new Promise((resolve, reject) => {
        const db = new duckdb.Database(dbFile, hasParquet ? {} : { access_mode: 'READ_ONLY' }, (openErr) => {
            if (openErr) return reject(openErr);
            const con = db.connect();
            const queryAll = (sql) => new Promise((res, rej) => con.all(sql, (e, rows) => (e ? rej(e) : res(rows || []))));

            (async () => {
                try {
                    const records = [];
                    const limClause = limit && limit > 0 ? ` LIMIT ${Number(limit)}` : '';

                    const loadTable = async (sourceExpr, type, titleCol, dateCol) => {
                        const dirCol = type === 'movie' ? 'directors' : 'created_by AS directors';
                        const rows = await queryAll(
                            `SELECT id, ${titleCol} AS title_val, ${dateCol} AS date_val, original_language, genres, ${dirCol}, production_companies FROM ${sourceExpr}${limClause}`
                        );
                        for (const row of rows) {
                            if (limit && records.length >= limit) break;
                            const mapped = {
                                id: row.id,
                                original_language: row.original_language,
                                genres: row.genres,
                                directors: row.directors,
                                production_companies: row.production_companies
                            };
                            if (type === 'movie') {
                                mapped.title = row.title_val;
                                mapped.release_date = row.date_val;
                            } else {
                                mapped.name = row.title_val;
                                mapped.first_air_date = row.date_val;
                            }
                            const rec = buildCatalogRecord(mapped, type);
                            if (!rec) continue;
                            if (!rec.key && rec.original_language !== 'it') continue;
                            records.push(rec);
                        }
                    };

                    if (hasParquet) {
                        if (fs.existsSync(moviesParquet)) {
                            await loadTable(`read_parquet(${sqlPath(moviesParquet)})`, 'movie', 'title', 'release_date');
                        }
                        if (fs.existsSync(tvParquet) && (!limit || records.length < limit)) {
                            await loadTable(`read_parquet(${sqlPath(tvParquet)})`, 'series', 'name', 'first_air_date');
                        }
                    } else {
                        await loadTable('movies', 'movie', 'title', 'release_date');
                        if (!limit || records.length < limit) {
                            await loadTable('tv', 'series', 'name', 'first_air_date');
                        }
                    }

                    con.close(() => db.close(() => resolve(records)));
                } catch (err) {
                    con.close(() => db.close(() => reject(err)));
                }
            })();
        });
    });
}

/**
 * Estrae le righe `ita: true` per tutti i titoli la cui lingua originale è l'italiano (`original_language === 'it'`).
 * Semantica condivisa del file: `ita: true` = «disponibile in italiano» (doppiaggio documentato oppure `original_language = 'it'`).
 * @param {Array<object>} catalogRecords
 * @returns {Array<{ t: 'movie'|'tv', id: number, ita: true }>}
 */
function extractItalianOriginalRows(catalogRecords) {
    const out = [];
    const seen = new Set();

    for (const r of catalogRecords || []) {
        if (!r || r.original_language !== 'it') continue;
        const t = r.type === 'movie' ? 'movie' : 'tv';
        const numId = Number.isFinite(r.numId) ? r.numId : Number(String(r.id || '').split(':').pop());
        if (!Number.isFinite(numId)) continue;
        const k = `${t}:${numId}`;
        if (seen.has(k)) continue;
        seen.add(k);
        out.push({ t, id: numId, ita: true });
    }

    return out;
}

/**
 * Esegue la riconciliazione tra catalogo e voci Antonio Genna.
 * @param {Array<object>} catalogRecords Record del catalogo YACA
 * @param {Array<object>} agEntries Voci estratte dagli indici AG
 * @returns {{
 *   catalogStats: { total: number, trueCount: number, nullCount: number, falseCount: number },
 *   agStats: { totalExtracted: number, matchedTrue: number, ambiguousNull: number, unmatchedZero: number },
 *   annotations: Array<{ id: string, type: string, title: string, year: number|null, ita: boolean|null, matchReason?: string }>,
 *   agResults: Array<{ agEntry: object, status: true|null, matchedId: string|null, reason: string }>
 * }}
 */
function matchCatalog(catalogRecords, agEntries) {
    // 1. Indicizzazione del catalogo per titolo normalizzato, titolo principale e token fuzzy
    const byKey = new Map();
    const byMainKey = new Map();
    const byToken = new Map();
    const hasGenreMeta = catalogRecords.some((r) => typeof r.isAnim === 'boolean');

    for (let i = 0; i < catalogRecords.length; i++) {
        const rec = catalogRecords[i];
        if (!rec || !rec.key) continue;
        if (!byKey.has(rec.key)) {
            byKey.set(rec.key, []);
        }
        byKey.get(rec.key).push(rec);

        const mainKey = rec.mainKey !== undefined ? rec.mainKey : getMainTitleKey(rec.title);
        if (mainKey && mainKey !== rec.key) {
            if (!byMainKey.has(mainKey)) {
                byMainKey.set(mainKey, []);
            }
            byMainKey.get(mainKey).push(rec);
        }

        const uniqueToks = new Set(rec.toks);
        for (const t of uniqueToks) {
            if (!byToken.has(t)) {
                byToken.set(t, []);
            }
            byToken.get(t).push(i);
        }
    }

    const df = (t) => (byToken.get(t) || []).length;

    const filterCandidates = (cands, ag) => {
        let pool = cands;
        // R3 preventiva: esclude candidati di tipo incompatibile quando la zona ha tipo certo ('movie'|'series').
        if (ag.type === 'movie' || ag.type === 'series') {
            pool = pool.filter((c) => c.type === ag.type);
        }
        // Zona anim/anim-film: quando il catalogo porta i generi TMDB, accetta solo opere con genere Animazione (id 16),
        // preservando eventuali record con isAnim === undefined in cataloghi misti.
        if (ag.isAnimZone && hasGenreMeta) {
            pool = pool.filter((c) => c.isAnim !== false);
        }
        return pool;
    };

    const disambiguatePool = (cands, ag, prefix) => {
        if (cands.length === 1) {
            return { hit: cands[0], reason: prefix === 'R' ? 'R1_single_candidate' : `${prefix}_single` };
        }

        let pool = cands;
        let yearConflict = false;
        const hint = ag.qualifierHint || ag.studioHint || null;

        if (ag.year !== null && ag.year !== undefined) {
            const exactYear = pool.filter((c) => c.year === ag.year);
            if (exactYear.length === 1) {
                return {
                    hit: exactYear[0],
                    reason: prefix === 'R' ? 'R2_exact_year' : `${prefix}_year`
                };
            }
            if (exactYear.length > 1) {
                pool = exactYear;
            } else {
                const yearRes = resolveByYearWithMargin(pool, ag.year, ag.type);
                if (yearRes && (!ag.directors || !yearRes.hit.directors || directorsMatch(ag.directors, yearRes.hit.directors))) {
                    return {
                        hit: yearRes.hit,
                        reason: prefix === 'R' ? yearRes.reason : `${prefix}_year`
                    };
                }
                if (pool.some((c) => typeof c.year === 'number' && !isNaN(c.year))) {
                    yearConflict = true;
                }
            }
        }

        if (pool.length > 1 && hint) {
            const hintMatches = pool.filter((c) => qualifierMatchesCandidate(hint, c));
            if (hintMatches.length === 1 && !yearConflict) {
                return { hit: hintMatches[0], reason: `${prefix}_qualifier_hint` };
            }
            if (hintMatches.length > 0) pool = hintMatches;
        }

        if (pool.length > 1 && ag.directors) {
            const dirMatches = pool.filter((c) => directorsMatch(ag.directors, c.directors));
            if (dirMatches.length === 1) {
                return { hit: dirMatches[0], reason: `${prefix}_director` };
            }
            if (dirMatches.length > 0) pool = dirMatches;
        }

        if (yearConflict) {
            // Tutti i candidati avevano anno incompatibile e né hint né regia li hanno confermati:
            // segnala year_mismatch così matchCatalog può tentare byMainKey / fuzzy_strict.
            return { hit: null, pool: [], reason: 'year_mismatch' };
        }

        if (pool.length > 1 && ag.type) {
            const typeMatches = pool.filter((c) => c.type === ag.type);
            if (typeMatches.length === 1) {
                return {
                    hit: typeMatches[0],
                    reason: prefix === 'R' ? 'R3_zone_type' : `${prefix}_type`
                };
            }
        }

        return {
            hit: null,
            pool,
            reason: prefix === 'R' ? 'R4_unresolved_homonym' : `${prefix}_ambiguous`
        };
    };

    // Tracciamento decisioni
    const matchedRecordIds = new Set();
    const ambiguousRecordIds = new Set();
    const agResults = [];

    let agMatchedTrue = 0;
    let agAmbiguousNull = 0;
    let agUnmatchedZero = 0;

    // 2. Scala di match per ciascuna voce AG
    for (const ag of agEntries) {
        let cands = filterCandidates(byKey.get(ag.key) || [], ag);
        let lookupKey = ag.key;

        // Ripiego suffisso "3D" (es. "Megamind 3D" -> "Megamind") solo se nessuna corrispondenza esatta
        if (cands.length === 0 && /\s+3d$/i.test(ag.key)) {
            const no3d = ag.key.replace(/\s+3d$/i, '').trim();
            if (extractTokens(no3d).length > 0) {
                const no3dCands = filterCandidates(byKey.get(no3d) || [], ag);
                if (no3dCands.length > 0) {
                    cands = no3dCands;
                    lookupKey = no3d;
                }
            }
        }

        // Ripiego qualificatore generico fra parentesi (es. "Pinocchio (Disney)" o "Good Boy (Komasa, 2025)")
        if (cands.length === 0 && ag.baseKey && ag.qualifierHint) {
            const baseCands = filterCandidates(byKey.get(ag.baseKey) || [], ag);
            if (baseCands.length === 1) {
                if (qualifierMatchesCandidate(ag.qualifierHint, baseCands[0])) {
                    cands = baseCands;
                    lookupKey = ag.baseKey;
                }
            } else if (baseCands.length > 1) {
                const hinted = baseCands.filter((c) => qualifierMatchesCandidate(ag.qualifierHint, c));
                if (hinted.length > 0) {
                    cands = hinted;
                    lookupKey = ag.baseKey;
                } else {
                    cands = baseCands;
                    lookupKey = ag.baseKey;
                }
            }
        }

        if (cands.length > 0) {
            const res = disambiguatePool(cands, ag, 'R');
            if (res.hit) {
                matchedRecordIds.add(res.hit.id);
                agMatchedTrue++;
                agResults.push({ agEntry: ag, status: true, matchedId: res.hit.id, reason: res.reason });
                continue;
            } else if (res.pool && res.pool.length > 1) {
                res.pool.forEach((c) => ambiguousRecordIds.add(c.id));
                agAmbiguousNull++;
                agResults.push({ agEntry: ag, status: null, matchedId: null, reason: res.reason });
                continue;
            }
            // Se res.reason === 'year_mismatch', non tronca prima di tentare byMainKey e fuzzy_strict
        }

        // Match esatto sul titolo principale prima del sottotitolo (" - ", ": "), es. "Gli Incredibili"
        const mainCands = filterCandidates(byMainKey.get(lookupKey) || [], ag);
        if (mainCands.length > 0) {
            const res = disambiguatePool(mainCands, ag, 'main_prefix');
            if (res.hit) {
                matchedRecordIds.add(res.hit.id);
                agMatchedTrue++;
                agResults.push({ agEntry: ag, status: true, matchedId: res.hit.id, reason: res.reason });
                continue;
            } else if (res.pool && res.pool.length > 1) {
                res.pool.forEach((c) => ambiguousRecordIds.add(c.id));
                agAmbiguousNull++;
                agResults.push({ agEntry: ag, status: null, matchedId: null, reason: res.reason });
                continue;
            }
        }

        // cands.length === 0 (o year_mismatch): tentiamo il fuzzy stretto
        const cardToks = extractTokens(lookupKey);
        let fuzzyResolved = null;
        let fuzzyReason = null;

        if (cardToks.length > 0) {
            // Cerca le posting del token più raro della voce AG
            const sortedByDf = [...cardToks].sort((x, y) => df(x) - df(y));
            const rareTok = sortedByDf[0];
            const postings = byToken.get(rareTok) || [];

            const hits = filterCandidates(
                postings
                    .map((idx) => catalogRecords[idx])
                    .filter((r) => isStrictContainment(cardToks, r.toks, df)),
                ag
            );

            if (hits.length > 0) {
                const res = disambiguatePool(hits, ag, 'fuzzy_strict');
                if (res.hit) {
                    fuzzyResolved = res.hit;
                    fuzzyReason = res.reason;
                } else if (res.pool && res.pool.length > 1) {
                    res.pool.forEach((c) => ambiguousRecordIds.add(c.id));
                    agAmbiguousNull++;
                    agResults.push({ agEntry: ag, status: null, matchedId: null, reason: 'fuzzy_strict_ambiguous' });
                    continue;
                }
            }
        }

        if (fuzzyResolved) {
            matchedRecordIds.add(fuzzyResolved.id);
            agMatchedTrue++;
            agResults.push({ agEntry: ag, status: true, matchedId: fuzzyResolved.id, reason: fuzzyReason });
        } else {
            // Nessun candidato trovato nel catalogo
            agUnmatchedZero++;
            agResults.push({ agEntry: ag, status: null, matchedId: null, reason: 'no_candidate_in_db' });
        }
    }

    // 3. Assegnazione stato finale a ciascun record di catalogo:
    // - true: associato univocamente a una voce AG
    // - null: coinvolto in un'indecisione da omonimia (senza aver ottenuto un true)
    // - false: nessuna traccia AG toccata
    let trueCount = 0;
    let nullCount = 0;
    let falseCount = 0;

    const annotations = new Array(catalogRecords.length);
    for (let i = 0; i < catalogRecords.length; i++) {
        const rec = catalogRecords[i];
        let itaStatus;

        if (matchedRecordIds.has(rec.id)) {
            itaStatus = true;
            trueCount++;
        } else if (ambiguousRecordIds.has(rec.id)) {
            itaStatus = null;
            nullCount++;
        } else {
            itaStatus = false;
            falseCount++;
        }

        annotations[i] = {
            id: rec.id,
            type: rec.type,
            title: rec.title,
            year: rec.year,
            ita: itaStatus
        };
    }

    const byReason = {};
    for (const res of agResults) {
        if (res.reason) {
            byReason[res.reason] = (byReason[res.reason] || 0) + 1;
        }
    }

    return {
        catalogStats: {
            total: catalogRecords.length,
            trueCount,
            nullCount,
            falseCount
        },
        agStats: {
            totalExtracted: agEntries.length,
            matchedTrue: agMatchedTrue,
            ambiguousNull: agAmbiguousNull,
            unmatchedZero: agUnmatchedZero,
            byReason
        },
        annotations,
        agResults
    };
}

module.exports = {
    STOPWORDS,
    extractTokens,
    getMainTitleKey,
    parseIsAnim,
    parseDirectorNames,
    directorsMatch,
    qualifierMatchesCandidate,
    isStrictContainment,
    resolveByYearWithMargin,
    buildCatalogRecord,
    loadCatalogFromJsonl,
    loadCatalogFromParquet,
    extractItalianOriginalRows,
    matchCatalog
};
