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
        const parti = str.split(':').map(p => p.trim()).filter(Boolean);
        const prefisso = parti[0];
        // La base di un id TIPIZZATO tiene il tipo: `tmdb:tv:1396` resta `tmdb:tv:1396`, perche'
        // `tmdb:1396` e' la chiave di un film e i due collidono (film e serie con lo stesso numero).
        // L'id senza tipo (`tmdb:1396`) resta com'e'. Un id con stagione/episodio (`tmdb:123:1:5`)
        // si riduce al titolo senza tipo, che e' quello che le altre funzioni confrontano.
        const tipo = parti[1] && /^[a-z]+$/i.test(parti[1]) ? parti[1].toLowerCase() : null;
        const numerico = normalizeContentId(str);
        if (!numerico) return str;
        return tipo ? `${prefisso}:${tipo}:${numerico}` : `${prefisso}:${numerico}`;
    }
    return str;
}

module.exports = { normalizeContentId, getBaseId };
