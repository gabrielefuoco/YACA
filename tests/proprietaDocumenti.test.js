/**
 * tests/proprietaDocumenti.test.js
 *
 * TEST DI PROPRIETÀ DEI DOCUMENTI (Ticket 26, Decisione 6).
 * "Un confine dichiarato non è un confine imposto" — questo test legge il codice sorgente
 * per difendere i confini di proprietà definiti nel grilling:
 *
 * 1. Proprietà di UserAccount:
 *    Il modello UserAccount appartiene IN ESCLUSIVA al modulo configurazione (`src/configurazione/`).
 *    Nessun file al di fuori del modulo può importare direttamente UserAccount.
 *
 * 2. Proprietà di AddonConfig.profiles[]:
 *    L'anagrafica dei profili appartiene al modulo Profilo (`src/profile/`).
 *    Eventuali file esterni che leggono o scrivono `profiles` devono essere esplicitamente
 *    dichiarati nell'allowlist motivata.
 */

const fs = require('fs');
const path = require('path');

const SRC_DIR = path.resolve(__dirname, '../src');

function getAllJsFiles(dir, fileList = []) {
    const files = fs.readdirSync(dir);
    for (const file of files) {
        const fullPath = path.join(dir, file);
        const stat = fs.statSync(fullPath);
        if (stat.isDirectory()) {
            getAllJsFiles(fullPath, fileList);
        } else if (file.endsWith('.js')) {
            fileList.push(fullPath);
        }
    }
    return fileList;
}

describe('Test di Proprietà dei Documenti (Ticket 26, Decisione 6)', () => {
    const allFiles = getAllJsFiles(SRC_DIR);

    describe('1. Confine UserAccount (Modulo Configurazione)', () => {
        /**
         * Allowlist rigorosa: solo il modulo configurazione e la definizione stessa del modello
         * possono importare UserAccount.
         */
        const ALLOWED_USER_ACCOUNT_IMPORTERS = new Set([
            'src/models/UserAccount.js',
            'src/configurazione/door.js'
        ]);

        test('nessun file fuori dal modulo configurazione importa UserAccount', () => {
            const infringements = [];

            for (const file of allFiles) {
                const relativePath = path.relative(path.resolve(__dirname, '..'), file).replace(/\\/g, '/');
                if (ALLOWED_USER_ACCOUNT_IMPORTERS.has(relativePath)) {
                    continue;
                }

                const content = fs.readFileSync(file, 'utf8');
                // Cerca importazioni di UserAccount (require(.../UserAccount...))
                const importsUserAccount = /require\(['"][^'"]*models\/UserAccount['"]\)/.test(content);

                if (importsUserAccount) {
                    infringements.push(relativePath);
                }
            }

            expect(infringements).toEqual([]);
        });
    });

    describe('2. Confine Profiles[] (Modulo Profilo)', () => {
        /**
         * Allowlist esplicita e motivata per l'accesso a `profiles`:
         * Qualsiasi file esterno deve essere formalmente dichiarato qui con il suo motivo.
         */
        const ALLOWED_PROFILES_TOUCHERS = new Set([
            // Owner del dominio profili
            'src/profile/door.js',
            'src/profile/index.js',
            'src/profile/context.js',
            'src/profile/ProfileBuilder.js',
            'src/profile/ProfileScorer.js',
            'src/profile/anagrafica.js',
            'src/profile/tipo.js',
            // Seed dei cataloghi per modalità: legge i profili per ricavare la lista di default
            // quando `config.cataloghi[modo]` è assente (stessa lettura di manifest/Esplora).
            'src/profile/cataloghiDefault.js',
            'src/profile/cataloghiEsplora.js',
            'src/profile/models/ProfileUiState.js',

            // Definizione del modello schema AddonConfig
            'src/models/AddonConfig.js',
            'src/models/UserConfig.js',

            // Rotte dedicate all'anagrafica profili e configurazione
            'src/api/profiles.js',
            'src/api/profilo.js',
            'src/api/configure/index.js',
            'src/api/configure/profileProcessor.js',
            'src/api/configure/validators.js',

            // Auth: proietta i profili dell'utente sulla sessione/login
            'src/api/auth/index.js',

            // Stremio Manifest & Reconciler: legge i profili per comporre il manifest attivo
            'src/api/stremio.js',
            'src/stremio/manifest.js',
            'src/stremio/fingerprint.js',
            'src/stremio/reconciler.js',

            // Il resolver degli scaffali legge i segnali del profilo attivo (stessa lettura di
            // manifest.js) per dire al grafo quali semi usare quando il manifest viene costruito
            // senza una richiesta di catalogo che li abbia già calcolati.
            'src/stremio/shelvesResolver.js',

            // Motori e cataloghi: lettura del contesto profilo attivo (activeProfileId)
            'src/stremio/catalogHandler.js',
            'src/infra/helpers.js',

            // Modello libreria per il ripiego transizionale
            'src/library/models/UserLibraryOrder.js',
            'src/library/reader.js',

            // Ticket 22: la guardia del waterfall legge `selectedPresets` del profilo attivo (quali righe
            // hero sono accese) per dire al motore fra quali deduplicare. E' la stessa lettura che fa
            // `src/stremio/manifest.js`, non una scrittura di configurazione.
            'src/pool/index.js',

            // Cataloghi manuali (handoff-v3 §2): vivono nel modulo profilo e aggiornano l'impronta del
            // manifest / disattivano la creazione rimossa dai profili.
            'src/profile/cataloghiManuali.js'
        ]);

        test('i file che accedono ad AddonConfig.profiles[] appartengono all allowlist motivata', () => {
            const infringements = [];

            for (const file of allFiles) {
                const relativePath = path.relative(path.resolve(__dirname, '..'), file).replace(/\\/g, '/');
                if (ALLOWED_PROFILES_TOUCHERS.has(relativePath)) {
                    continue;
                }

                const content = fs.readFileSync(file, 'utf8');
                // Cerca accessi espliciti a .profiles su oggetti di configurazione
                const touchesProfiles = /\b(addonConfig|configDoc|userConfig|existingConfig|updateData)\.profiles\b/.test(content) ||
                                       /\$set\s*:\s*\{[^}]*profiles/s.test(content);

                if (touchesProfiles) {
                    infringements.push(relativePath);
                }
            }

            expect(infringements).toEqual([]);
        });
    });

    describe('3. Confine Chiavi API da process.env (Grep a zero fuori dal modulo configurazione)', () => {
        test('nessun file fuori da src/configurazione legge direttamente process.env.*_API_KEY', () => {
            const infringements = [];

            for (const file of allFiles) {
                const relativePath = path.relative(path.resolve(__dirname, '..'), file).replace(/\\/g, '/');
                if (relativePath.startsWith('src/configurazione/')) {
                    continue;
                }

                const content = fs.readFileSync(file, 'utf8');
                // Regex per process.env.<NOME>_API_KEY
                const readsApiKey = /process\.env\.[A-Za-z0-9_]*API_KEY\b/.test(content);

                if (readsApiKey) {
                    infringements.push(relativePath);
                }
            }

            expect(infringements).toEqual([]);
        });
    });
});

describe('Ingestione Stremio: niente conteggi gonfiati, niente date inventate', () => {
    // Il sync faceva `$inc: episodesWatched: 1` a ogni giro e metteva `new Date()` quando la
    // sorgente non dichiarava una data: nel database sono arrivate cronologie con 30360
    // «visioni» e titoli «visti oggi» che nessuno aveva guardato oggi.
    it('non incrementa episodesWatched e non inventa lastWatchedAt', () => {
        const fs = require('fs');
        const path = require('path');
        const sorgente = fs.readFileSync(path.join(__dirname, '..', 'src', 'profile', 'ProfileBuilder.js'), 'utf8');
        const blocco = sorgente.slice(sorgente.indexOf('syncStremioData'));
        expect(blocco).not.toMatch(/\$inc:\s*\{\s*episodesWatched/);
        expect(blocco).not.toMatch(/lastWatched:\s*new Date\(\)\s*\)/);
    });
});

describe('I dati di visione si leggono da Stremio, non si inventano', () => {
    const ProfileBuilder = require('../src/profile/ProfileBuilder');

    it('prende state.lastWatched e state.timesWatched quando ci sono', () => {
        const dati = ProfileBuilder.datiVisioneDaStremio({
            state: { lastWatched: '2026-05-29T19:51:21.453Z', timesWatched: 3, timeOffset: 100 }
        });
        expect(dati.ultima.toISOString()).toBe('2026-05-29T19:51:21.453Z');
        expect(dati.conteggio).toBe(3);
    });

    it('senza una data dichiarata restituisce null, non «adesso»', () => {
        const dati = ProfileBuilder.datiVisioneDaStremio({ state: { timesWatched: 0 }, _ctime: '2026-05-29T19:51:09.483Z' });
        expect(dati.ultima).toBeNull();
        expect(dati.conteggio).toBe(0);
    });

    it('un elemento senza state (amato/preferito) non produce né data né conteggio', () => {
        const dati = ProfileBuilder.datiVisioneDaStremio({ id: 'tt1234567', name: 'Qualcosa' });
        expect(dati.ultima).toBeNull();
        expect(dati.conteggio).toBeNull();
    });
});

describe('Nessuna scrittura di cronologia inventa la data', () => {
    const fs = require('fs');
    const path = require('path');
    const sorgente = fs.readFileSync(path.join(__dirname, '..', 'src', 'profile', 'ProfileBuilder.js'), 'utf8');

    it("non usa `new Date()` come data di una visione", () => {
        // Le uniche `new Date()` ammesse sono l'istante d'inserimento di un documento nuovo
        // (lo schema impone una data) e il timestamp di stato della sincronizzazione.
        const righe = sorgente.split(String.fromCharCode(10)).filter(r => r.includes('new Date()') && !r.trim().startsWith('*') && !r.trim().startsWith('//'));
        for (const riga of righe) {
            expect(riga).toMatch(/lastSync|setOperazione\.lastWatchedAt = new Date\(\)/);
        }
    });

    it('scrive `lastWatchedAt` solo quando la voce porta una data', () => {
        // La forma ammessa è lo spread condizionale: `...(item.at ? { lastWatchedAt: item.at } : {})`.
        // Vietata la forma nuda, che scriverebbe `undefined`/`null` nel campo obbligatorio.
        const righe = sorgente.split(String.fromCharCode(10));
        const nude = righe.filter(r => /^\s*lastWatchedAt:\s*item\.at,?\s*$/.test(r));
        expect(nude).toEqual([]);
    });
});
