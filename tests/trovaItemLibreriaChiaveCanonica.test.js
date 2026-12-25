/**
 * `trovaItemLibreria` deve tornare null per una chiave canonica (`movie:1420`) senza
 * chiedere a Mongoose di fare il cast di `_id` (che in produzione è un CastError → 500
 * su `DELETE /api/profilo/libreria/movie:1420`). Misura la forma del filtro: `_id`
 * compare solo quando l'id è davvero un ObjectId a 24 esadecimali.
 */
jest.mock('../src/library/models', () => {
    const chiamate = [];
    const model = {
        __chiamate: chiamate,
        __reset() { chiamate.length = 0; },
        findOne: async (filtro) => {
            chiamate.push(filtro);
            // Simula il cast di Mongoose: `_id` non ObjectId → CastError.
            const conId = (filtro.$or || []).find(c => c && Object.prototype.hasOwnProperty.call(c, '_id'));
            if (conId && !/^[0-9a-fA-F]{24}$/.test(String(conId._id))) {
                throw new Error('Cast to ObjectId failed for value "' + conId._id + '"');
            }
            return null;
        }
    };
    model.getModel = () => model;
    return { UserLibraryItem: model, WatchHistory: model };
});

const { trovaItemLibreria } = require('../src/library/reader');
const { UserLibraryItem } = require('../src/library/models');

describe('trovaItemLibreria e la chiave canonica', () => {
    beforeEach(() => UserLibraryItem.__reset());

    test('movie:1420 non produce un $or con _id (nessun CastError)', async () => {
        const esito = await trovaItemLibreria({ addonUuid: 'a', itemId: 'movie:1420' });
        expect(esito).toBeNull();
        const filtro = UserLibraryItem.__chiamate[0];
        expect(filtro.$or).toEqual([{ itemId: 'movie:1420' }]);
    });

    test('un ObjectId a 24 hex continua a cercare anche su _id', async () => {
        await trovaItemLibreria({ addonUuid: 'a', itemId: '0123456789abcdef01234567' });
        const filtro = UserLibraryItem.__chiamate[0];
        expect(filtro.$or).toHaveLength(2);
        expect(filtro.$or[1]).toEqual({ _id: '0123456789abcdef01234567' });
    });
});
