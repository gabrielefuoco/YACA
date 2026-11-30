const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const {
    matchCatalog,
    extractTokens,
    isStrictContainment,
    resolveByYearWithMargin
} = require('../src/match');
const { normBase, parseIndexPage } = require('../src/parse');

test('match.js - Percorso 1: Titolo unico -> true', () => {
    const catalog = [
        {
            id: 'tmdb:movie:101',
            type: 'movie',
            title: 'Titolo Unico Film',
            year: 2020,
            key: normBase('Titolo Unico Film'),
            toks: extractTokens(normBase('Titolo Unico Film'))
        }
    ];

    const agEntries = [
        {
            href: 'film1/solocandidato.htm',
            rawTitle: 'Titolo Unico Film',
            cleanTitle: 'Titolo Unico Film',
            key: normBase('Titolo Unico Film'),
            year: null,
            zone: 'film',
            type: 'movie'
        }
    ];

    const result = matchCatalog(catalog, agEntries);
    assert.equal(result.catalogStats.trueCount, 1);
    assert.equal(result.catalogStats.nullCount, 0);
    assert.equal(result.catalogStats.falseCount, 0);

    const annotated = result.annotations[0];
    assert.equal(annotated.id, 'tmdb:movie:101');
    assert.equal(annotated.ita, true);
});

test('match.js - Percorso 2: Anno esatto disambigua fra omonimi -> true', () => {
    const catalog = [
        {
            id: 'tmdb:movie:201',
            type: 'movie',
            title: 'Omonimo Test',
            year: 1995,
            key: normBase('Omonimo Test'),
            toks: extractTokens(normBase('Omonimo Test'))
        },
        {
            id: 'tmdb:movie:202',
            type: 'movie',
            title: 'Omonimo Test',
            year: 2015,
            key: normBase('Omonimo Test'),
            toks: extractTokens(normBase('Omonimo Test'))
        }
    ];

    const agEntries = [
        {
            href: 'film1/omonimo95.htm',
            rawTitle: 'Omonimo Test (1995)',
            cleanTitle: 'Omonimo Test',
            key: normBase('Omonimo Test'),
            year: 1995,
            zone: 'film',
            type: 'movie'
        }
    ];

    const result = matchCatalog(catalog, agEntries);
    assert.equal(result.catalogStats.trueCount, 1);
    assert.equal(result.catalogStats.falseCount, 1);

    const hit = result.annotations.find((r) => r.id === 'tmdb:movie:201');
    assert.equal(hit.ita, true, 'Il candidato 1995 deve essere true');

    const notHit = result.annotations.find((r) => r.id === 'tmdb:movie:202');
    assert.equal(notHit.ita, false, 'Il candidato 2015 non toccato deve essere false');
});

test('match.js - Percorso 3: Zona->Tipo disambigua omonimi (film vs serie) -> true', () => {
    const catalog = [
        {
            id: 'tmdb:movie:301',
            type: 'movie',
            title: 'Omonimo Per Tipo',
            year: 2010,
            key: normBase('Omonimo Per Tipo'),
            toks: extractTokens(normBase('Omonimo Per Tipo'))
        },
        {
            id: 'tmdb:tv:302',
            type: 'series',
            title: 'Omonimo Per Tipo',
            year: 2010,
            key: normBase('Omonimo Per Tipo'),
            toks: extractTokens(normBase('Omonimo Per Tipo'))
        }
    ];

    // AG da zona Cinema (film) senza anno
    const agEntries = [
        {
            href: 'film1/omonimotipo.htm',
            rawTitle: 'Omonimo Per Tipo',
            cleanTitle: 'Omonimo Per Tipo',
            key: normBase('Omonimo Per Tipo'),
            year: null,
            zone: 'film',
            type: 'movie'
        }
    ];

    const result = matchCatalog(catalog, agEntries);
    const movieHit = result.annotations.find((r) => r.id === 'tmdb:movie:301');
    assert.equal(movieHit.ita, true, 'La zona film deve risolvere il movie');

    const tvHit = result.annotations.find((r) => r.id === 'tmdb:tv:302');
    assert.equal(tvHit.ita, false, 'La serie tv non toccata deve rimanere false');
});

test('match.js - Percorso 4: Fuzzy stretto per contenimento di token', () => {
    // 007 - Thunderball, operazione tuono ↔ Agente 007 - Thunderball - Operazione tuono
    const catalog = [
        {
            id: 'tmdb:movie:007',
            type: 'movie',
            title: 'Agente 007 - Thunderball - Operazione tuono',
            year: 1965,
            key: normBase('Agente 007 - Thunderball - Operazione tuono'),
            toks: extractTokens(normBase('Agente 007 - Thunderball - Operazione tuono'))
        }
    ];

    const agEntries = [
        {
            href: 'film1/thunderball.htm',
            rawTitle: '007 - Thunderball, operazione tuono',
            cleanTitle: '007 - Thunderball, operazione tuono',
            key: normBase('007 - Thunderball, operazione tuono'),
            year: null,
            zone: 'film',
            type: 'movie'
        }
    ];

    const result = matchCatalog(catalog, agEntries);
    assert.equal(result.catalogStats.trueCount, 1);
    const hit = result.annotations[0];
    assert.equal(hit.id, 'tmdb:movie:007');
    assert.equal(hit.ita, true);
});

test('match.js - Fuzzy stretto rifiuta token singolo comune (df > 3) come rumore: 6 Teen vs Teen Wolf', () => {
    // Popoliamo un catalogo con più titoli aventi "teen" per simulare df > 3
    const catalog = [
        { id: '1', type: 'movie', title: 'Teen Wolf', key: normBase('Teen Wolf'), toks: extractTokens(normBase('Teen Wolf')) },
        { id: '2', type: 'movie', title: 'Teen Titans', key: normBase('Teen Titans'), toks: extractTokens(normBase('Teen Titans')) },
        { id: '3', type: 'movie', title: 'Teen Beach', key: normBase('Teen Beach'), toks: extractTokens(normBase('Teen Beach')) },
        { id: '4', type: 'movie', title: 'Teen Spirit', key: normBase('Teen Spirit'), toks: extractTokens(normBase('Teen Spirit')) }
    ];

    // Voce AG: "6 Teen" -> token ['teen'] (poiché 6 ha lunghezza 1 o viene rimosso)
    const agEntries = [
        {
            href: 'film1/teen.htm',
            rawTitle: '6 Teen',
            cleanTitle: '6 Teen',
            key: normBase('6 Teen'),
            year: null,
            zone: 'film',
            type: 'movie'
        }
    ];

    const result = matchCatalog(catalog, agEntries);
    // Non deve fare match falso positivo su Teen Wolf!
    const hitWolf = result.annotations.find((r) => r.title === 'Teen Wolf');
    assert.equal(hitWolf.ita, false);
    assert.equal(result.catalogStats.trueCount, 0);
});

test('match.js - Caso indecidibile (omonimia senza anno e stesso tipo) -> null su tutti i candidati', () => {
    const catalog = [
        {
            id: 'tmdb:movie:501',
            type: 'movie',
            title: 'Omonimo Irrisolto',
            year: 1980,
            key: normBase('Omonimo Irrisolto'),
            toks: extractTokens(normBase('Omonimo Irrisolto'))
        },
        {
            id: 'tmdb:movie:502',
            type: 'movie',
            title: 'Omonimo Irrisolto',
            year: 2010,
            key: normBase('Omonimo Irrisolto'),
            toks: extractTokens(normBase('Omonimo Irrisolto'))
        }
    ];

    // AG senza anno: non può decidere quale dei due film sia
    const agEntries = [
        {
            href: 'film1/ambiguo.htm',
            rawTitle: 'Omonimo Irrisolto',
            cleanTitle: 'Omonimo Irrisolto',
            key: normBase('Omonimo Irrisolto'),
            year: null,
            zone: 'film',
            type: 'movie'
        }
    ];

    const result = matchCatalog(catalog, agEntries);
    assert.equal(result.catalogStats.trueCount, 0);
    assert.equal(result.catalogStats.nullCount, 2, 'Tutti i candidati devono ricevere null');
    assert.equal(result.catalogStats.falseCount, 0);

    assert.equal(result.annotations[0].ita, null);
    assert.equal(result.annotations[1].ita, null);
});

test('match.js - Titoli catalogo non toccati da AG restano false', () => {
    const catalog = [
        {
            id: 'tmdb:movie:999',
            type: 'movie',
            title: 'Titolo Totalmente Sconosciuto Ad AG',
            year: 2023,
            key: normBase('Titolo Totalmente Sconosciuto Ad AG'),
            toks: extractTokens(normBase('Titolo Totalmente Sconosciuto Ad AG'))
        }
    ];

    const agEntries = [];
    const result = matchCatalog(catalog, agEntries);
    assert.equal(result.catalogStats.falseCount, 1);
    assert.equal(result.annotations[0].ita, false);
});

test('match.js - isStrictContainment: regola df <= 3 per token singolo condiviso', () => {
    const rareDf = () => 1;
    const commonDf = () => 5;

    // 2 o più token condivisi -> true
    assert.equal(isStrictContainment(['la', 'casa'], ['la', 'casa', 'stregata'], commonDf), true);

    // singolo token condiviso raro (df <= 3) -> true
    assert.equal(isStrictContainment(['eva'], ['eva', 'kant'], rareDf), true);

    // singolo token condiviso comune (df > 3) -> false
    assert.equal(isStrictContainment(['teen'], ['teen', 'wolf'], commonDf), false);
});

test('match.js - resolveByYearWithMargin: disambiguazione anno e margine', () => {
    // 1. exact unique -> hit
    const cands1 = [
        { id: '1', year: 2020, type: 'movie' },
        { id: '2', year: 2010, type: 'movie' }
    ];
    const res1 = resolveByYearWithMargin(cands1, 2020, 'movie');
    assert.ok(res1);
    assert.equal(res1.hit.id, '1');
    assert.equal(res1.reason, 'R2_exact_year');

    // 2. exact multiple -> null
    const cands2 = [
        { id: '1', year: 2020, type: 'movie' },
        { id: '2', year: 2020, type: 'movie' }
    ];
    const res2 = resolveByYearWithMargin(cands2, 2020, 'movie');
    assert.equal(res2, null);

    // 3. ±1 unique with nothing at distance 2-4 -> hit with motive R2_year_margin_1yr
    const cands3 = [
        { id: '1', year: 1982, type: 'movie' },
        { id: '2', year: 2017, type: 'movie' }
    ];
    const res3 = resolveByYearWithMargin(cands3, 1983, 'movie');
    assert.ok(res3);
    assert.equal(res3.hit.id, '1');
    assert.equal(res3.reason, 'R2_year_margin_1yr');

    // 4. ±1 but another candidate at 3 years -> null
    const cands4 = [
        { id: '1', year: 1982, type: 'movie' },
        { id: '2', year: 1986, type: 'movie' } // distance = |1986 - 1983| = 3
    ];
    const res4 = resolveByYearWithMargin(cands4, 1983, 'movie');
    assert.equal(res4, null);
});

test('match.js - Percorso 2b: R2_year_margin_1yr risolve scarto anno ±1 e riporta motivo', () => {
    const catalog = [
        {
            id: 'tmdb:movie:1982',
            type: 'movie',
            title: 'Blade Runner',
            year: 1982,
            key: normBase('Blade Runner'),
            toks: extractTokens(normBase('Blade Runner'))
        },
        {
            id: 'tmdb:movie:2017',
            type: 'movie',
            title: 'Blade Runner',
            year: 2017,
            key: normBase('Blade Runner'),
            toks: extractTokens(normBase('Blade Runner'))
        }
    ];

    const agEntries = [
        {
            href: 'film1/br83.htm',
            rawTitle: 'Blade Runner (1983)',
            cleanTitle: 'Blade Runner',
            key: normBase('Blade Runner'),
            year: 1983,
            zone: 'film',
            type: 'movie'
        }
    ];

    const result = matchCatalog(catalog, agEntries);
    assert.equal(result.catalogStats.trueCount, 1);
    assert.equal(result.catalogStats.falseCount, 1);

    const hit = result.annotations.find((r) => r.id === 'tmdb:movie:1982');
    assert.equal(hit.ita, true);

    const agRes = result.agResults.find((r) => r.matchedId === 'tmdb:movie:1982');
    assert.equal(agRes.reason, 'R2_year_margin_1yr');
    assert.equal(result.agStats.byReason['R2_year_margin_1yr'], 1);
});

test('match.js - Regressione: le tre index fixtures in tests/fixtures/ producono lo stesso numero di match CERTE', () => {
    const catalog = [
        {
            id: 'tmdb:movie:101',
            type: 'movie',
            title: 'Titolo Unico Film',
            year: 2020,
            key: normBase('Titolo Unico Film'),
            toks: extractTokens(normBase('Titolo Unico Film'))
        },
        {
            id: 'tmdb:movie:201',
            type: 'movie',
            title: 'Omonimo Test',
            year: 1995,
            key: normBase('Omonimo Test'),
            toks: extractTokens(normBase('Omonimo Test'))
        },
        {
            id: 'tmdb:movie:202',
            type: 'movie',
            title: 'Omonimo Test',
            year: 2015,
            key: normBase('Omonimo Test'),
            toks: extractTokens(normBase('Omonimo Test'))
        },
        {
            id: 'tmdb:movie:301',
            type: 'movie',
            title: 'Omonimo Per Tipo',
            year: 2010,
            key: normBase('Omonimo Per Tipo'),
            toks: extractTokens(normBase('Omonimo Per Tipo'))
        },
        {
            id: 'tmdb:tv:302',
            type: 'series',
            title: 'Omonimo Per Tipo',
            year: 2010,
            key: normBase('Omonimo Per Tipo'),
            toks: extractTokens(normBase('Omonimo Per Tipo'))
        },
        {
            id: 'tmdb:movie:007',
            type: 'movie',
            title: 'Agente 007 - Thunderball - Operazione tuono',
            year: 1965,
            key: normBase('Agente 007 - Thunderball - Operazione tuono'),
            toks: extractTokens(normBase('Agente 007 - Thunderball - Operazione tuono'))
        },
        { id: '1', type: 'movie', title: 'Teen Wolf', year: 1985, key: normBase('Teen Wolf'), toks: extractTokens(normBase('Teen Wolf')) },
        { id: '2', type: 'movie', title: 'Teen Titans', year: 2003, key: normBase('Teen Titans'), toks: extractTokens(normBase('Teen Titans')) },
        { id: '3', type: 'movie', title: 'Teen Beach', year: 2013, key: normBase('Teen Beach'), toks: extractTokens(normBase('Teen Beach')) },
        { id: '4', type: 'movie', title: 'Teen Spirit', year: 2018, key: normBase('Teen Spirit'), toks: extractTokens(normBase('Teen Spirit')) },
        {
            id: 'tmdb:movie:501',
            type: 'movie',
            title: 'Omonimo Irrisolto',
            year: 1980,
            key: normBase('Omonimo Irrisolto'),
            toks: extractTokens(normBase('Omonimo Irrisolto'))
        },
        {
            id: 'tmdb:movie:502',
            type: 'movie',
            title: 'Omonimo Irrisolto',
            year: 2010,
            key: normBase('Omonimo Irrisolto'),
            toks: extractTokens(normBase('Omonimo Irrisolto'))
        },
        {
            id: 'tmdb:movie:999',
            type: 'movie',
            title: 'Titolo Totalmente Sconosciuto Ad AG',
            year: 2023,
            key: normBase('Titolo Totalmente Sconosciuto Ad AG'),
            toks: extractTokens(normBase('Titolo Totalmente Sconosciuto Ad AG'))
        }
    ];

    const fixtures = ['fixture-film.htm', 'fixture-soap.htm', 'fixture-telefilm.htm'];
    const allEntries = [];
    for (const f of fixtures) {
        const html = fs.readFileSync(path.resolve(__dirname, 'fixtures', f), 'latin1');
        const zone = f.replace('fixture-', '').replace('.htm', '');
        const entries = parseIndexPage(html, zone);
        allEntries.push(...entries);
    }

    const result = matchCatalog(catalog, allEntries);
    assert.equal(result.catalogStats.trueCount, 5);
});

test('match.js - Impedisce match cross-tipo (serie/soap non deve matchare un film omonimo)', () => {
    const catalog = [
        {
            id: 'tmdb:movie:1907',
            type: 'movie',
            title: 'The Beach',
            year: 2000,
            key: normBase('The Beach'),
            toks: extractTokens(normBase('The Beach'))
        }
    ];
    const agEntries = [
        {
            href: 'novelas/thebeach.htm',
            rawTitle: 'The Beach',
            cleanTitle: 'The Beach',
            key: normBase('The Beach'),
            year: null,
            zone: 'soap',
            type: 'series',
            isAnimZone: false
        }
    ];

    const result = matchCatalog(catalog, agEntries);
    assert.equal(result.catalogStats.trueCount, 0);
    assert.equal(result.annotations[0].ita, false);
});

test('match.js - Zona anim-film disambigua omonimi tramite genere animazione, prefisso sottotitolo, suffisso 3D e regia', () => {
    const catalog = [
        {
            id: 'tmdb:movie:10191',
            type: 'movie',
            title: 'Dragon Trainer',
            year: 2010,
            key: normBase('Dragon Trainer'),
            toks: extractTokens(normBase('Dragon Trainer')),
            isAnim: true
        },
        {
            id: 'tmdb:movie:1087192',
            type: 'movie',
            title: 'Dragon Trainer',
            year: 2025,
            key: normBase('Dragon Trainer'),
            toks: extractTokens(normBase('Dragon Trainer')),
            isAnim: false
        },
        {
            id: 'tmdb:movie:9806',
            type: 'movie',
            title: 'Gli Incredibili - Una "normale" famiglia di supereroi',
            year: 2004,
            key: normBase('Gli Incredibili - Una "normale" famiglia di supereroi'),
            toks: extractTokens(normBase('Gli Incredibili - Una "normale" famiglia di supereroi')),
            isAnim: true
        },
        {
            id: 'tmdb:movie:38055',
            type: 'movie',
            title: 'Megamind',
            year: 2010,
            key: normBase('Megamind'),
            toks: extractTokens(normBase('Megamind')),
            isAnim: true
        },
        {
            id: 'tmdb:movie:812',
            type: 'movie',
            title: 'Aladdin',
            year: 1992,
            key: normBase('Aladdin'),
            toks: extractTokens(normBase('Aladdin')),
            isAnim: true,
            directors: 'Ron Clements, John Musker'
        },
        {
            id: 'tmdb:movie:343693',
            type: 'movie',
            title: 'Aladdin',
            year: 1992,
            key: normBase('Aladdin'),
            toks: extractTokens(normBase('Aladdin')),
            isAnim: true,
            directors: 'Other Director'
        }
    ];

    const agEntries = [
        { href: 'film1/dragontrainer.htm', rawTitle: 'Dragon Trainer', key: 'dragon trainer', year: null, zone: 'anim-film', type: 'movie', isAnimZone: true },
        { href: 'film/gliincredibili.htm', rawTitle: 'Incredibili (Gli)', key: 'gli incredibili', year: null, zone: 'anim-film', type: 'movie', isAnimZone: true },
        { href: 'film1/megamind3d.htm', rawTitle: 'Megamind 3D', key: 'megamind 3d', year: null, zone: 'anim-film', type: 'movie', isAnimZone: true },
        { href: 'film/aladdin.htm', rawTitle: 'Aladdin', key: 'aladdin', year: 1992, directors: 'Ron Clements, John Musker', zone: 'anim-film', type: 'movie', isAnimZone: true }
    ];

    const result = matchCatalog(catalog, agEntries);
    const byId = new Map(result.annotations.map((a) => [a.id, a.ita]));
    assert.equal(byId.get('tmdb:movie:10191'), true);
    assert.equal(byId.get('tmdb:movie:1087192'), false);
    assert.equal(byId.get('tmdb:movie:9806'), true);
    assert.equal(byId.get('tmdb:movie:38055'), true);
    assert.equal(byId.get('tmdb:movie:812'), true);
    assert.equal(byId.get('tmdb:movie:343693'), false);
});

test('match.js - extractItalianOriginalRows: marca original_language="it" per movie e tv', () => {
    const { extractItalianOriginalRows } = require('../src/match');
    const rows = extractItalianOriginalRows([
        { id: 'tmdb:movie:10', numId: 10, type: 'movie', original_language: 'it' },
        { id: 'tmdb:tv:20', numId: 20, type: 'series', original_language: 'it' },
        { id: 'tmdb:movie:30', numId: 30, type: 'movie', original_language: 'en' }
    ]);
    assert.deepEqual(rows, [
        { t: 'movie', id: 10, ita: true },
        { t: 'tv', id: 20, ita: true }
    ]);
});

test('match.js - Regressione I musicanti di Brema (1997): year_mismatch su omonimi vecchi non blocca fuzzy_strict', () => {
    const catalog = [
        {
            id: 'tmdb:movie:33108',
            type: 'movie',
            title: 'I musicanti di Brema',
            year: 1969,
            key: normBase('I musicanti di Brema'),
            toks: extractTokens(normBase('I musicanti di Brema')),
            isAnim: true,
            directors: 'Инесса Ковалевская'
        },
        {
            id: 'tmdb:movie:154482',
            type: 'movie',
            title: 'I musicanti di Brema',
            year: 1922,
            key: normBase('I musicanti di Brema'),
            toks: extractTokens(normBase('I musicanti di Brema')),
            isAnim: true,
            directors: 'Walt Disney'
        },
        {
            id: 'tmdb:movie:78694',
            type: 'movie',
            title: 'La banda del rock - I musicanti di Brema',
            year: 1997,
            key: normBase('La banda del rock - I musicanti di Brema'),
            toks: extractTokens(normBase('La banda del rock - I musicanti di Brema')),
            isAnim: true,
            directors: JSON.stringify([{ name: 'Eberhard Junkersdorf' }, { name: 'Jürgen Richter' }, { name: 'Michael Coldewey' }])
        }
    ];
    const agEntries = [
        {
            href: 'film/imusicantidibrema.htm',
            rawTitle: 'Musicanti di Brema (I)',
            key: 'i musicanti di brema',
            year: 1997,
            directors: 'Michale Coldewey, Eberhard Junkersdorf, Juergen Richter',
            zone: 'anim-film',
            type: 'movie',
            isAnimZone: true
        }
    ];

    const res = matchCatalog(catalog, agEntries);
    const byId = new Map(res.annotations.map((a) => [a.id, a.ita]));
    assert.equal(byId.get('tmdb:movie:78694'), true, 'deve trovare La banda del rock - I musicanti di Brema (1997)');
    assert.equal(byId.get('tmdb:movie:33108'), false);
    assert.equal(byId.get('tmdb:movie:154482'), false);
});

test('match.js - qualifierHint generico, registi non latini, 3 omonimi con nome proprio/sottostringa e parseIsAnim delimitato', () => {
    const { parseIsAnim } = require('../src/match');
    assert.equal(parseIsAnim('[{"id":160,"name":"Other"}]'), false, 'id 160 non deve attivare genere 16');
    assert.equal(parseIsAnim('[{"id":16,"name":"Animation"}]'), true);

    const catalog = [
        // 1) Pinocchio con qualifierHint (Disney) vs altri
        {
            id: 'tmdb:movie:10895',
            type: 'movie',
            title: 'Pinocchio',
            year: 1940,
            key: 'pinocchio',
            toks: ['pinocchio'],
            isAnim: true,
            companies: JSON.stringify([{ name: 'Walt Disney Productions' }])
        },
        {
            id: 'tmdb:movie:136619',
            type: 'movie',
            title: 'Pinocchio',
            year: 2012,
            key: 'pinocchio',
            toks: ['pinocchio'],
            isAnim: true,
            companies: JSON.stringify([{ name: 'Comet Film' }])
        },
        // 2) Regista non latino su TMDB (Blame!): resta null senza esplodere
        {
            id: 'tmdb:movie:409421',
            type: 'movie',
            title: 'Blame!',
            year: 2017,
            key: 'blame',
            toks: ['blame'],
            isAnim: true,
            directors: JSON.stringify([{ name: '瀬下寛之' }])
        },
        {
            id: 'tmdb:movie:276903',
            type: 'movie',
            title: 'Blame!',
            year: 2017,
            key: 'blame',
            toks: ['blame'],
            isAnim: true,
            directors: JSON.stringify([{ name: 'Other' }])
        },
        // 3) Tre omonimi: "Luca" non deve fare substring match con "Lucas"; "John" non deve scegliere per nome proprio
        {
            id: 'tmdb:movie:701',
            type: 'movie',
            title: 'Tre Omonimi',
            year: 2010,
            key: 'tre omonimi',
            toks: ['tre', 'omonimi'],
            isAnim: true,
            directors: JSON.stringify([{ name: 'John Lucas' }])
        },
        {
            id: 'tmdb:movie:702',
            type: 'movie',
            title: 'Tre Omonimi',
            year: 2010,
            key: 'tre omonimi',
            toks: ['tre', 'omonimi'],
            isAnim: true,
            directors: JSON.stringify([{ name: 'John Smith' }])
        },
        {
            id: 'tmdb:movie:703',
            type: 'movie',
            title: 'Tre Omonimi',
            year: 2010,
            key: 'tre omonimi',
            toks: ['tre', 'omonimi'],
            isAnim: true,
            directors: JSON.stringify([{ name: 'Mark Brown' }])
        }
    ];

    const agEntries = [
        {
            href: 'film/pinocchio.htm',
            rawTitle: 'Pinocchio (Disney)',
            key: 'pinocchio disney',
            baseKey: 'pinocchio',
            qualifierHint: 'disney',
            year: null,
            zone: 'anim-film',
            type: 'movie',
            isAnimZone: true
        },
        {
            href: 'film1/blame.htm',
            rawTitle: 'Blame!',
            key: 'blame',
            year: 2017,
            directors: 'Hiroyuki Seshita',
            zone: 'anim-film',
            type: 'movie',
            isAnimZone: true
        },
        {
            href: 'film1/treomonimi.htm',
            rawTitle: 'Tre Omonimi',
            key: 'tre omonimi',
            year: 2010,
            directors: 'Luca Bianchi',
            zone: 'anim-film',
            type: 'movie',
            isAnimZone: true
        }
    ];

    const res = matchCatalog(catalog, agEntries);
    const byId = new Map(res.annotations.map((a) => [a.id, a.ita]));
    assert.equal(byId.get('tmdb:movie:10895'), true, 'Pinocchio (Disney) deve risolversi via qualifierHint');
    assert.equal(byId.get('tmdb:movie:136619'), false);
    assert.equal(byId.get('tmdb:movie:409421'), null, 'regista non latino su TMDB lascia omonimia irrisolta (null)');
    assert.equal(byId.get('tmdb:movie:276903'), null);
    assert.equal(byId.get('tmdb:movie:701'), null, 'Luca non deve fare substring match con John Lucas');
    assert.equal(byId.get('tmdb:movie:702'), null);
    assert.equal(byId.get('tmdb:movie:703'), null);
});
