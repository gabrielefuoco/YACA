/**
 * La connessione a Mongo non deve uccidere l'app.
 *
 * Il 29/11/2026 il DNS SRV di Atlas ha risposto `ESERVFAIL`: `connectDB` faceva `process.exit(1)`,
 * Docker riavviava, e per minuti il sito non aveva profilo né cataloghi (dieci riavvii in un'ora).
 * Un catalogo Stremio non ha bisogno di Mongo: l'app resta in piedi e riprova.
 */
jest.mock('mongoose', () => ({
    connect: jest.fn(),
    set: jest.fn()
}));

describe('src/db/connection', () => {
    beforeEach(() => {
        jest.resetModules();
        jest.clearAllMocks();
        jest.useFakeTimers();
    });

    afterEach(() => {
        jest.useRealTimers();
    });

    it('se Atlas non risponde non esce: logga e riprova', async () => {
        // Il mock va preso DOPO `resetModules`: altrimenti si guarda l'istanza vecchia.
        const mongoose = require('mongoose');
        mongoose.connect.mockRejectedValueOnce(new Error('querySrv ESERVFAIL'));
        const uscita = jest.spyOn(process, 'exit').mockImplementation(() => { throw new Error('process.exit chiamato'); });
        const connectDB = require('../src/db/connection');

        await expect(connectDB()).resolves.toBeNull();
        expect(uscita).not.toHaveBeenCalled();

        // La riprova e' programmata: al prossimo giro la connessione riesce.
        mongoose.connect.mockResolvedValueOnce({ connection: { host: 'atlas' } });
        await jest.advanceTimersByTimeAsync(6000);
        expect(mongoose.connect).toHaveBeenCalledTimes(2);
        uscita.mockRestore();
    });

    it('imposta i timeout corti: una rotta che usa Mongo non resta appesa dieci secondi', () => {
        const mongoose = require('mongoose');
        require('../src/db/connection');
        expect(mongoose.set).toHaveBeenCalledWith('bufferTimeoutMS', 3000);
    });
});
