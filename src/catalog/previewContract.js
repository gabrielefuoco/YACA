// src/catalog/previewContract.js

/**
 * CONTRATTO DELL'ANTEPRIMA CATALOGO (Ticket 23).
 *
 * "Il contratto dell'anteprima è nel tipo, i numeri nel servire."
 *
 * Il modulo dichiara COSA un'anteprima deve rispondere:
 * - Le card (titolo, poster, anno, badge ita, durata, voto) con cap a 20
 * - La FORMA della diagnosi (candidati, entrati, tagliati per filtro)
 *
 * I numeri (conteggi e ragioni dello scarto) li produce il servire nella rotta
 * di anteprima (src/api/configurazione.js), che è l'unico che sa perché un titolo
 * è stato scartato.
 */

const PREVIEW_CAP = 20;

const DEFAULT_TAGLIATI_SHAPE = Object.freeze({
    ita: 0,
    kids: 0,
    genere: 0,
    gia_visto: 0,
    qualita: 0,
    collezioni: 0
});

/**
 * Formatta la risposta di anteprima secondo il contratto canonico.
 *
 * @param {Object} params
 * @param {string|null} [params.name]
 * @param {string} [params.type]
 * @param {Array<Object>} [params.cards]
 * @param {Object} [params.diagnosi]
 * @param {number} [params.total]
 * @param {boolean} [params.spenta]
 * @returns {Object} Risposta conforme al contratto
 */
function formatPreviewResponse({
    name = null,
    type = 'movie',
    cards = [],
    diagnosi = {},
    total = null,
    spenta = false
} = {}) {
    const rawCards = Array.isArray(cards) ? cards : [];
    const cappedCards = rawCards.slice(0, PREVIEW_CAP).map(card => {
        // Id normalizzato (handoff v8 §9): la watchlist arriva con `tmdb:tv:79788` /
        // `tmdb:movie:79788`, gli altri cataloghi con `tmdb:79788` o `tt…`. Nelle card
        // (e solo lì) si collassa a `tmdb:<id>`; il tipo dell'opera lo dichiara `type`.
        const id = String(card.id || '').replace(/^tmdb:(movie|tv|series):(\d+)$/i, 'tmdb:$2');
        const titolo = card.titolo || card.title || card.name || '';
        const anno = card.anno || card.year || (card.releaseInfo ? String(card.releaseInfo).substring(0, 4) : '');
        const durata = card.durata ?? card.duration ?? card.runtime ?? null;
        const badgeIta = Boolean(card.badgeIta || card.tlBadge || card.isDubbed || (titolo && titolo.includes('[ITA]')));
        const poster = card.poster || null;
        const voto = Number(card.voto ?? card.vote_average ?? card.imdbRating ?? 0);
        const cardType = card.type || type;
        const anime = Boolean(card.anime ?? card.is_anime ?? false);

        return {
            id,
            titolo,
            title: titolo,
            poster,
            anno,
            year: anno,
            badgeIta,
            durata,
            duration: durata,
            voto,
            type: cardType,
            anime
        };
    });

    const entrati = cappedCards.length;
    const candidati = typeof diagnosi?.candidati === 'number'
        ? diagnosi.candidati
        : Math.max(rawCards.length, entrati);

    const tagliati = {
        ...DEFAULT_TAGLIATI_SHAPE,
        ...(diagnosi?.tagliati || {})
    };

    const formattedDiagnosis = {
        candidati,
        entrati,
        tagliati
    };

    return {
        name: name ? String(name).trim() : null,
        type: type === 'series' || type === 'tv' ? 'tv' : 'movie',
        items: cappedCards,
        cards: cappedCards,
        diagnosi: formattedDiagnosis,
        total: total !== null && total !== undefined ? total : entrati,
        ...(spenta ? { spenta: true } : {})
    };
}

module.exports = {
    PREVIEW_CAP,
    DEFAULT_TAGLIATI_SHAPE,
    formatPreviewResponse
};
