/**
 * L'indice dei poster in RAM.
 *
 * Il difetto che difende: `esistePosterInCache` faceva una `fs.statSync` per titolo (20 a pagina,
 * 49 sull'intera pagina). L'insieme dei file cambia solo quando il drenatore scrive o il GC
 * cancella, non fra una richiesta e l'altra.
 */
const fs = require('fs');
const os = require('os');
const path = require('path');

describe('posterIndex', () => {
    let cartella;
    let posterIndex;

    beforeEach(() => {
        cartella = fs.mkdtempSync(path.join(os.tmpdir(), 'yaca-poster-index-'));
        process.env.ERDB_CACHE_DIR = cartella;
        jest.resetModules();
        posterIndex = require('../src/posters/posterIndex');
        posterIndex.azzera();
    });

    afterEach(() => {
        delete process.env.ERDB_CACHE_DIR;
        fs.rmSync(cartella, { recursive: true, force: true });
    });

    it('carica i nomi presenti e risponde senza toccare il disco', async () => {
        fs.writeFileSync(path.join(cartella, 'a.jpg'), 'x');
        fs.writeFileSync(path.join(cartella, 'b.jpg'), 'x');
        await posterIndex.caricaSeNecessario();
        expect(posterIndex.caricato()).toBe(true);

        const stat = jest.spyOn(fs, 'statSync');
        expect(posterIndex.esiste('a.jpg')).toBe(true);
        expect(posterIndex.esiste('manca.jpg')).toBe(false);
        // Il punto del fix: nessuna syscall per sapere se il file c'è.
        expect(stat).not.toHaveBeenCalled();
        stat.mockRestore();
    });

    it('prima del caricamento si comporta come prima (statSync)', () => {
        fs.writeFileSync(path.join(cartella, 'c.jpg'), 'x');
        const stat = jest.spyOn(fs, 'statSync');
        expect(posterIndex.esiste('c.jpg')).toBe(true);
        expect(posterIndex.esiste('manca.jpg')).toBe(false);
        expect(stat).toHaveBeenCalled();
        stat.mockRestore();
    });

    it('il drenatore aggiunge, il GC toglie', async () => {
        await posterIndex.caricaSeNecessario();
        expect(posterIndex.esiste('nuovo.jpg')).toBe(false);
        posterIndex.aggiungi('nuovo.jpg');
        expect(posterIndex.esiste('nuovo.jpg')).toBe(true);
        posterIndex.rimuovi('nuovo.jpg');
        expect(posterIndex.esiste('nuovo.jpg')).toBe(false);
    });

    it('una cartella assente è un insieme vuoto, non un errore', async () => {
        process.env.ERDB_CACHE_DIR = path.join(cartella, 'non-esiste');
        jest.resetModules();
        const altro = require('../src/posters/posterIndex');
        altro.azzera();
        await expect(altro.caricaSeNecessario()).resolves.toBeInstanceOf(Set);
        expect(altro.caricato()).toBe(true);
        expect(altro.esiste('qualsiasi.jpg')).toBe(false);
    });
});

describe('il boot carica l\'indice (senza, il fix non esiste)', () => {
    it('index.js chiama caricaSeNecessario all\'avvio', () => {
        // Il difetto trovato dall'audit: l'indice c'era ma nessuno lo caricava, quindi `esiste`
        // ricadeva sulla statSync per ogni item e il guadagno era zero.
        const sorgente = fs.readFileSync(path.join(__dirname, '..', 'index.js'), 'utf8');
        expect(sorgente).toMatch(/posterIndex'\)\.caricaSeNecessario\(\)/);
    });
});
