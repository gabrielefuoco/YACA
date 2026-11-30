/**
 * parse.js
 * Estrazione e normalizzazione dei titoli dalle pagine d'indice di antoniogenna.net.
 *
 * Tre regole misurate sul sito (obbligatorie):
 * (a) I tag HTML si rimuovono SENZA inserire spazi: <b>A</b>capulco Bay -> Acapulco Bay.
 * (b) Articolo invertito: Titolo (Il) -> Il Titolo, e vale anche per l'inglese: Old Guard 2 (The) -> The Old Guard 2.
 * (c) (1983) fra parentesi finale = anno di disambiguazione, conservato a parte per match esatto.
 */

const ARTICLES = "il|lo|la|l'|l’|i|gli|le|un|uno|una|un'|the|a|an";
const ARTICLE_RE = new RegExp(`^(.*?)\\s*\\((${ARTICLES})\\)$`, 'i');
const TRAILING_PAREN_RE = /^(.*?)\s*\(([^()]+)\)$/;
const YEAR_RE = /\s*\((\d{4})\)\s*$/;

// Cartelle che non rappresentano titoli di opere doppiate (speciali, memorabilia, videogiochi, etc.)
const EXCLUDED_DIRS = new Set([
    'game', 'speciali', 'memorab', 'interviste', 'foto', 'adescr', 'ombra', 'gpdopp', 'romics', 'awards'
]);

/**
 * Rimuove i tag HTML senza inserire spazi e decodifica entità HTML di base.
 * @param {string} rawHtml 
 * @returns {string}
 */
function stripTags(rawHtml) {
    if (!rawHtml) return '';
    return String(rawHtml)
        .replace(/<[^>]*>/g, '') // Nessuno spazio: <b>A</b>capulco -> Acapulco
        .replace(/&nbsp;/gi, ' ')
        .replace(/&amp;/gi, '&')
        .replace(/&quot;/gi, '"')
        .replace(/&#39;|&apos;/gi, "'")
        .replace(/&#(\d+);/g, (_, code) => String.fromCharCode(parseInt(code, 10)))
        .replace(/\s+/g, ' ')
        .trim();
}

/**
 * Normalizzazione di base per matching lessicale (lowercase, rimozione accenti e punteggiatura).
 * @param {string} s 
 * @returns {string}
 */
function normBase(s) {
    return String(s || '')
        .toLowerCase()
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '')
        .replace(/[’'`"«»]/g, ' ')
        .replace(/[^a-z0-9\s]/g, ' ')
        .replace(/\s+/g, ' ')
        .trim();
}

/**
 * Applica la normalizzazione specifica di Antonio Genna:
 * - estrae l'anno di disambiguazione finale (1983)
 * - inverte l'articolo in coda (Italiano o Inglese)
 * - calcola il titolo pulito leggibile e la chiave di match
 * @param {string} rawTitle 
 * @returns {{ cleanTitle: string, key: string, year: number|null }}
 */
function normalizeAgTitle(rawTitle) {
    if (!rawTitle) {
        return { cleanTitle: '', key: '', year: null, baseKey: null, qualifierHint: null };
    }

    let s = rawTitle.trim();
    let year = null;
    let article = null;
    let qualifierRaw = null;

    // Estrae anno finale (YYYY), articolo invertito e eventuale qualificatore finale in qualsiasi ordine
    // es. "Old Guard (2020) (The)", "Pinocchio (1940) (Disney)", "Old Guard 2 (The) (2024)"
    for (let pass = 0; pass < 3; pass++) {
        if (year === null) {
            const yearMatch = s.match(YEAR_RE);
            if (yearMatch) {
                year = parseInt(yearMatch[1], 10);
                s = s.replace(YEAR_RE, '').trim();
                continue;
            }
        }
        if (article === null) {
            const artMatch = s.match(ARTICLE_RE);
            if (artMatch) {
                s = artMatch[1].trim();
                article = artMatch[2].trim();
                continue;
            }
        }
        if (qualifierRaw === null) {
            const parenMatch = s.match(TRAILING_PAREN_RE);
            if (parenMatch) {
                const beforeParen = parenMatch[1].trim();
                const hintRaw = parenMatch[2].trim();
                if (beforeParen && normBase(hintRaw) && !/^\d{4}$/.test(hintRaw)) {
                    s = beforeParen;
                    qualifierRaw = hintRaw;
                    continue;
                }
            }
        }
        break;
    }

    // Se c'era un qualificatore generico (es. "Pinocchio (Disney)"), la chiave primaria `key`
    // lo conserva intero, mentre `baseKey` + `qualifierHint` servono solo come hint in fallback.
    let baseKey = null;
    let qualifierHint = null;
    let sForKey = s;
    if (qualifierRaw !== null) {
        const normHint = normBase(qualifierRaw);
        const baseForKey = article ? `${article} ${s}` : s;
        const computedBaseKey = normBase(baseForKey);
        if (computedBaseKey && normHint) {
            baseKey = computedBaseKey;
            qualifierHint = normHint;
        }
        sForKey = `${s} (${qualifierRaw})`;
    }

    // (b) Articolo invertito: "Titolo (Il)" -> "Il Titolo"
    let cleanTitle = sForKey;
    if (article) {
        const capArticle = article.charAt(0).toUpperCase() + article.slice(1);
        cleanTitle = `${capArticle} ${sForKey}`;
        sForKey = `${article} ${sForKey}`;
    }

    return {
        cleanTitle,
        key: normBase(sForKey),
        year,
        baseKey,
        qualifierHint
    };
}

/**
 * Normalizza il nome della zona o del file indice di Antonio Genna.
 * @param {string} zoneOrFile
 * @returns {string}
 */
function normalizeZoneName(zoneOrFile) {
    const raw = String(zoneOrFile || 'film').replace(/\.htm$/i, '').toLowerCase();
    if (raw.startsWith('anim-film')) return 'anim-film';
    if (raw.startsWith('film-mini')) return 'film-mini';
    if (raw.startsWith('film-corti')) return 'film-corti';
    return raw.split('-')[0];
}

/**
 * Mappa la zona (o prefisso file) nel tipo catalogo YACA ('movie', 'series', o null se mista).
 * `anim-film` (Zona Cinema d'Animazione) è `movie`; `film-mini` (Sceneggiati e miniserie TV)
 * ospita sia miniserie TV sia film TV su TMDB, quindi è lasciata mista (`null`).
 * @param {string} zone
 * @returns {'movie'|'series'|null}
 */
function zoneToType(zone) {
    const z = normalizeZoneName(zone);
    if (z === 'film-mini') return null;
    if (z === 'anim-film' || z.startsWith('film')) return 'movie';
    return 'series'; // telefilm, anim, soap
}

/**
 * Estrae tutte le voci di doppiaggio da una pagina HTML d'indice di Antonio Genna.
 * @param {string} html Contenuto HTML (decodificato windows-1252 o stringa)
 * @param {string} [zoneOrFile='film'] Nome della zona o del file per determinare il tipo
 * @returns {Array<{ href: string, rawTitle: string, cleanTitle: string, key: string, year: number|null, studioHint: string|null, zone: string, type: 'movie'|'series'|null, isAnimZone: boolean }>}
 */
function parseIndexPage(html, zoneOrFile = 'film') {
    if (!html) return [];

    const zone = normalizeZoneName(zoneOrFile);
    const type = zoneToType(zone);
    const isAnimZone = zone === 'anim' || zone === 'anim-film';

    const re = /<a[^>]*href\s*=\s*["']?([^"'\s>]+)["']?[^>]*>([\s\S]*?)<\/a>/gi;
    const entries = [];
    let m;

    while ((m = re.exec(html))) {
        const href = m[1].trim();

        // Deve essere un link a una scheda in una sottocartella, es. film1/xxx.htm o telefilm/xxx.htm
        const matchHref = href.match(/^([\w.-]+)\/([^/]+\.htm)$/i);
        if (!matchHref) continue;

        const subDir = matchHref[1].toLowerCase();
        if (EXCLUDED_DIRS.has(subDir)) continue;

        // (a) I tag si rimuovono SENZA spazi: <b>A</b>capulco -> Acapulco
        const rawTitle = stripTags(m[2]);
        if (!rawTitle) continue;

        const { cleanTitle, key, year, baseKey, qualifierHint } = normalizeAgTitle(rawTitle);
        if (!key) continue;

        entries.push({
            href,
            rawTitle,
            cleanTitle,
            key,
            year,
            baseKey,
            qualifierHint,
            zone,
            type,
            isAnimZone
        });
    }

    return entries;
}

const META_END_LABELS = 'REGIA|SOGGETTO|SCENEGGIATURA|MUSICHE|PRODUZIONE|DURATA|DISTRIBUZIONE|BASATO|DA UN|PERSONAGGI|ANIMAZIONE|VOCI|CAST|DOPPIAGGIO|ANNO|GENERE';

/**
 * Estrae anno di produzione e regia dalla scheda HTML di dettaglio di Antonio Genna.
 * Delimitata alle sole etichette di intestazione per non catturare anni o testi dal corpo della pagina.
 * @param {string} html
 * @returns {{ year: number|null, directors: string }}
 */
function parseDetailMeta(html) {
    if (!html) return { year: null, directors: '' };
    const txt = stripTags(html);
    const endBound = `(?=\\s*(?:${META_END_LABELS}):|$)`;

    let year = null;
    const prodRe = new RegExp(`PRODUZIONE:\\s*([^]*?)${endBound}`, 'g');
    for (const m of txt.matchAll(prodRe)) {
        const prodText = m[1].slice(0, 120);
        const prodYear = prodText.match(/\b(19\d{2}|20\d{2})\b/);
        if (prodYear) {
            year = parseInt(prodYear[1], 10);
            break;
        }
    }

    const dirMatch = txt.match(new RegExp(`REGIA:\\s*([^]*?)${endBound}`));
    const directors = dirMatch ? dirMatch[1].trim().slice(0, 300) : '';
    return { year: Number.isFinite(year) ? year : null, directors };
}

module.exports = {
    stripTags,
    normBase,
    normalizeAgTitle,
    normalizeZoneName,
    zoneToType,
    parseIndexPage,
    parseDetailMeta,
    ARTICLES,
    EXCLUDED_DIRS
};
