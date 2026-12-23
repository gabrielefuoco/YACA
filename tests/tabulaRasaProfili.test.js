/**
 * Ticket 06 — tabula rasa del modello profilo.
 *
 * Lo script una tantum deve: (1) elencare con precisione cosa butta, (2) non toccare
 * le credenziali, (3) far ripartire un account dal profilo «Generale» del ticket 01.
 * Qui si prova la parte pura (la lista e il conteggio prima/dopo su un db finto) e la
 * nascita del profilo di partenza in `UserConfig.saveUser`.
 */

const { COLLEZIONI_DA_BUTTARE, parseArgs, tabulaRasa } = require('../scripts/tabula-rasa-profili');
const { profiloDiPartenza } = require('../src/profile/door');
const { derivaLeve } = require('../src/profile/tipo');

function dbFinto(iniziale) {
    const dati = {};
    for (const [nome, quanti] of Object.entries(iniziale)) {
        dati[nome] = new Array(quanti).fill({}).map((_, i) => ({ _id: `${nome}-${i}` }));
    }
    const collezione = (nome) => ({
        countDocuments: jest.fn(async () => (dati[nome] || []).length),
        deleteMany: jest.fn(async () => {
            const quanti = (dati[nome] || []).length;
            dati[nome] = [];
            return { deletedCount: quanti };
        })
    });
    return { db: { collection: collezione }, dati };
}

describe('La lista della tabula rasa', () => {
    it('elenca tutte le collezioni del modello per profilo/modalità', () => {
        const nomi = COLLEZIONI_DA_BUTTARE.map(([nome]) => nome);
        expect(nomi).toEqual([
            'addonconfigs',
            'tasteprofiles',
            'watchhistories',
            'profileuistates',
            'userlibraryorders',
            'recommendationimpressions'
        ]);
    });

    it('NON butta le credenziali né la libreria dell\'account', () => {
        const nomi = COLLEZIONI_DA_BUTTARE.map(([nome]) => nome);
        expect(nomi).not.toContain('useraccounts');
        expect(nomi).not.toContain('userlibraryitems');
        expect(nomi).not.toContain('imdbtotmdbmappings');
    });

    it('ogni voce dichiara il perché (cosa c\'era dentro)', () => {
        for (const [, perche] of COLLEZIONI_DA_BUTTARE) {
            expect(typeof perche).toBe('string');
            expect(perche.length).toBeGreaterThan(10);
        }
    });
});

describe('Lo script: dry-run e --apply', () => {
    it('senza --apply non cancella niente: conta e basta', async () => {
        const { db, dati } = dbFinto({ addonconfigs: 3, tasteprofiles: 2, watchhistories: 5 });
        const esito = await tabulaRasa({ apply: false, db });

        expect(esito.apply).toBe(false);
        expect(esito.collezioni.find(c => c.nome === 'addonconfigs')).toMatchObject({ prima: 3, dopo: 3 });
        expect(dati.addonconfigs).toHaveLength(3);
    });

    it('con --apply svuota tutto e il conteggio dopo è zero', async () => {
        const { db, dati } = dbFinto({
            addonconfigs: 3,
            tasteprofiles: 2,
            watchhistories: 5,
            profileuistates: 1,
            userlibraryorders: 4,
            recommendationimpressions: 7
        });
        const esito = await tabulaRasa({ apply: true, db });

        for (const c of esito.collezioni) {
            expect(c.dopo).toBe(0);
        }
        expect(dati.addonconfigs).toEqual([]);
        expect(dati.watchhistories).toEqual([]);
    });

    it('una collezione già vuota (o assente) conta zero e non è un errore', async () => {
        const { db } = dbFinto({ addonconfigs: 2 });
        const esito = await tabulaRasa({ apply: true, db });

        const vuota = esito.collezioni.find(c => c.nome === 'tasteprofiles');
        expect(vuota).toMatchObject({ prima: 0, dopo: 0 });
    });

    it('parseArgs: il default è la simulazione', () => {
        expect(parseArgs([])).toEqual({ apply: false, help: false });
        expect(parseArgs(['--apply'])).toEqual({ apply: true, help: false });
        expect(parseArgs(['--help'])).toEqual({ apply: false, help: true });
    });
});

describe('Dopo la tabula rasa: l\'account riparte dal profilo «Generale»', () => {
    it('il profilo di partenza è un profilo persona completo e coerente col suo tipo', () => {
        const partenza = profiloDiPartenza();

        expect(partenza.id).toBeTruthy();
        expect(partenza.id).not.toBe('global');
        expect(partenza.id).not.toMatch(/^modo_/);
        expect(partenza.name).toBe('Generale');
        expect(partenza.tipo).toBe('generale');
        expect(partenza.sliders).toEqual({ tonalita: 0, notorieta: 0 });
        expect(partenza.settings.onlyIta).toBe(false);
        // nessun campo del modello superato
        expect(partenza.modo).toBeUndefined();
        expect(partenza.catalogs).toBeUndefined();
        expect(partenza.settings.typeSelectors).toBeUndefined();
        expect(partenza.settings.kidsMode).toBeUndefined();
        expect(derivaLeve(partenza.tipo).kids).toBe(false);
    });

    it('due profili di partenza non collidono: id opachi diversi', () => {
        expect(profiloDiPartenza().id).not.toBe(profiloDiPartenza().id);
    });
});
