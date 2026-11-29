/**
 * `normalizeContentId` e i formati che arrivano davvero.
 *
 * Difetto trovato dall'audit delle duplicazioni: per `tmdb:` prendeva l'**ultimo** segmento, quindi
 * un id episodio `tmdb:123:1:5` diventava `5` — il numero dell'episodio — e collideva con qualunque
 * titolo con id 5. Il primo segmento numerico è l'id del titolo.
 */
const { normalizeContentId, getBaseId } = require('../src/catalog/contentId');

describe('normalizeContentId', () => {
    it('id del titolo, anche con tipo e stagione/episodio', () => {
        expect(normalizeContentId('tmdb:123')).toBe('123');
        expect(normalizeContentId('tmdb:movie:123')).toBe('123');
        expect(normalizeContentId('tmdb:tv:1396')).toBe('1396');
        // Il caso del difetto: prima era '5'.
        expect(normalizeContentId('tmdb:123:1:5')).toBe('123');
    });

    it('la firma yaca e gli id IMDb restano sull ultimo segmento', () => {
        expect(normalizeContentId('yaca:abcdef:movie:tt123')).toBe('tt123');
        expect(normalizeContentId('tt0111161')).toBe('tt0111161');
        expect(normalizeContentId('kitsu:142')).toBe('142');
    });

    it('vuoto resta vuoto', () => {
        expect(normalizeContentId('')).toBe('');
        expect(normalizeContentId(null)).toBe('');
    });

    it('getBaseId: la base tiene il tipo (film e serie con lo stesso numero non collidono)', () => {
        // Il difetto introdotto ieri sera:  diventava , cioe' la chiave
        // di un FILM, e il merger dei consensi poteva fondere la serie col film omonimo.
        expect(getBaseId('tmdb:1396')).toBe('tmdb:1396');
        expect(getBaseId('tmdb:tv:1396')).toBe('tmdb:tv:1396');
        expect(getBaseId('tmdb:movie:1396')).toBe('tmdb:movie:1396');
        expect(getBaseId('tmdb:123:1:5')).toBe('tmdb:123');
    });
});
