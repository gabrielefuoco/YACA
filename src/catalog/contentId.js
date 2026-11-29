function normalizeContentId(id) {
    if (!id) return '';
    const parti = String(id).trim().split(':').map(p => p.trim()).filter(Boolean);
    if (parti.length <= 1) return parti[0] || '';

    // Supporta formati: 'tmdb:123', 'tmdb:movie:123', 'tmdb:123:1:5', 'yaca:signature:movie:tt123',
    // 'kitsu:142', 'anilist:21', 'tt123', '123'.
    //
    // Per i prefissi di provider l'id del **titolo** e' il primo segmento numerico, non l'ultimo:
    // con l'ultimo, un id episodio `tmdb:123:1:5` diventava `5`, cioe' il numero dell'episodio —
    // che collide con qualunque titolo con id 5. Per `yaca:` (firma) e per gli id IMDb resta
    // l'ultimo segmento, che e' quello giusto.
    const prefisso = parti[0].toLowerCase();
    if (prefisso === 'tmdb' || prefisso === 'kitsu' || prefisso === 'anilist') {
        const numerico = parti.slice(1).find(p => /^\d+$/.test(p));
        return numerico || parti[parti.length - 1];
    }
    return parti[parti.length - 1];
}

function getBaseId(id) {
    if (!id) return '';
    const str = String(id);
    if (str.startsWith('tmdb:') || str.startsWith('kitsu:') || str.startsWith('anilist:')) {
        // Stessa regola di `normalizeContentId`: con `tmdb:movie:123` la base e' `tmdb:123`, non
        // `tmdb:movie` (che non e' un id).
        const numerico = normalizeContentId(str);
        return numerico ? `${str.split(':')[0]}:${numerico}` : str;
    }
    return str;
}

module.exports = { normalizeContentId, getBaseId };
