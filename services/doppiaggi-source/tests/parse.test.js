const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('fs');
const path = require('path');
const {
    stripTags,
    normBase,
    normalizeAgTitle,
    parseIndexPage,
    zoneToType
} = require('../src/parse');

test('parse.js - Regola (a): rimozione tag SENZA spazi', () => {
    // <b>A</b>capulco Bay deve diventare Acapulco Bay (NON A capulco Bay)
    const raw = '<b>A</b>capulco Bay';
    const stripped = stripTags(raw);
    assert.equal(stripped, 'Acapulco Bay');

    const multiTag = '<font color=red><b>Z</b>orro</font> (1975)';
    assert.equal(stripTags(multiTag), 'Zorro (1975)');
});

test('parse.js - Regola (b): inversione articolo italiano e inglese', () => {
    // Italiano
    const itResult = normalizeAgTitle('Titolo (Il)');
    assert.equal(itResult.cleanTitle, 'Il Titolo');
    assert.equal(itResult.key, 'il titolo');

    const itLa = normalizeAgTitle('Famiglia (La)');
    assert.equal(itLa.cleanTitle, 'La Famiglia');
    assert.equal(itLa.key, 'la famiglia');

    const itApos = normalizeAgTitle("Ispettore Gadget (L')");
    assert.equal(itApos.cleanTitle, "L' Ispettore Gadget");
    assert.equal(itApos.key, 'l ispettore gadget');

    // Inglese (1.209 titoli misurati)
    const enResult = normalizeAgTitle('Old Guard 2 (The)');
    assert.equal(enResult.cleanTitle, 'The Old Guard 2');
    assert.equal(enResult.key, 'the old guard 2');

    const enA = normalizeAgTitle('Beautiful Mind (A)');
    assert.equal(enA.cleanTitle, 'A Beautiful Mind');
    assert.equal(enA.key, 'a beautiful mind');

    const enAn = normalizeAgTitle('American Werewolf (An)');
    assert.equal(enAn.cleanTitle, 'An American Werewolf');
    assert.equal(enAn.key, 'an american werewolf');
});

test('parse.js - Regola (c): anno di disambiguazione finale estratto esatto', () => {
    const res = normalizeAgTitle('Ispettore Gadget (L\') (1983)');
    assert.equal(res.year, 1983);
    assert.equal(res.cleanTitle, "L' Ispettore Gadget");
    assert.equal(res.key, 'l ispettore gadget');

    const res2 = normalizeAgTitle('Old Guard 2 (The) (2024)');
    assert.equal(res2.year, 2024);
    assert.equal(res2.cleanTitle, 'The Old Guard 2');
    assert.equal(res2.key, 'the old guard 2');

    const noYear = normalizeAgTitle('Titanic');
    assert.equal(noYear.year, null);
    assert.equal(noYear.cleanTitle, 'Titanic');
    assert.equal(noYear.key, 'titanic');
});

test('parse.js - Estrazione da fixture HTML e filtro cartelle escluse', () => {
    const fixturePath = path.resolve(__dirname, 'fixtures', 'fixture-film.htm');
    const html = fs.readFileSync(fixturePath, 'latin1');
    const entries = parseIndexPage(html, 'film');

    // Verifica che gli speciali/ siano esclusi
    const hasSpeciali = entries.some((e) => e.href.startsWith('speciali/'));
    assert.equal(hasSpeciali, false, 'Le cartelle speciali non devono produrre schede');

    // Verifica Acapulco Bay
    const acapulco = entries.find((e) => e.href === 'film1/acapulco.htm');
    assert.ok(acapulco, 'Acapulco Bay deve essere presente');
    assert.equal(acapulco.cleanTitle, 'Acapulco Bay');
    assert.equal(acapulco.type, 'movie');

    // Verifica Old Guard 2 (The) (2024)
    const oldGuard = entries.find((e) => e.href === 'film1/oldguard2.htm');
    assert.ok(oldGuard);
    assert.equal(oldGuard.cleanTitle, 'The Old Guard 2');
    assert.equal(oldGuard.year, 2024);
    assert.equal(oldGuard.type, 'movie');
});

test('parse.js - Mappatura zone -> tipo', () => {
    assert.equal(zoneToType('film'), 'movie');
    assert.equal(zoneToType('film-1'), 'movie');
    assert.equal(zoneToType('film-corti'), 'movie');
    assert.equal(zoneToType('film-mini'), null);
    assert.equal(zoneToType('anim-film-1.htm'), 'movie');
    assert.equal(zoneToType('telefilm'), 'series');
    assert.equal(zoneToType('anim'), 'series');
    assert.equal(zoneToType('soap'), 'series');
});

test('parse.js - anim-film, qualificatore generico, ordine (YYYY)/(The) e parseDetailMeta delimitato', () => {
    const { parseDetailMeta } = require('../src/parse');
    const html = '<a href="film/pinocchio.htm">Pinocchio (Disney)</a><a href="film1/frozen.htm">Frozen - Il regno di ghiaccio</a>';
    const entries = parseIndexPage(html, 'anim-film-2.htm');
    assert.equal(entries.length, 2);
    assert.equal(entries[0].type, 'movie');
    assert.equal(entries[0].isAnimZone, true);
    assert.equal(entries[0].key, 'pinocchio disney');
    assert.equal(entries[0].baseKey, 'pinocchio');
    assert.equal(entries[0].qualifierHint, 'disney');
    assert.equal(entries[1].zone, 'anim-film');
    assert.equal(entries[1].type, 'movie');

    // (YYYY) prima di (The) e prima di (Disney)
    const oldGuardOrder = normalizeAgTitle('Old Guard (2020) (The)');
    assert.equal(oldGuardOrder.year, 2020);
    assert.equal(oldGuardOrder.cleanTitle, 'The Old Guard');
    assert.equal(oldGuardOrder.key, 'the old guard');

    const pinocchioOrder = normalizeAgTitle('Pinocchio (1940) (Disney)');
    assert.equal(pinocchioOrder.year, 1940);
    assert.equal(pinocchioOrder.baseKey, 'pinocchio');
    assert.equal(pinocchioOrder.qualifierHint, 'disney');

    // parseDetailMeta normale
    const detailHtml = '<h1>"Aladdin"</h1><p>REGIA: Ron Clements, John Musker<br>PRODUZIONE: USA 1992</p>';
    const meta = parseDetailMeta(detailHtml);
    assert.equal(meta.year, 1992);
    assert.equal(meta.directors, 'Ron Clements, John Musker');

    // parseDetailMeta con PRODUZIONE senza anno e anno successivo nel corpo pagina: non deve catturare 2019 dal corpo
    const noYearProdHtml = '<h1>"Test"</h1><p>REGIA: Mario Rossi CAST: ... PRODUZIONE: USA DURATA: 90 min VOCI: doppiato nel 2019</p>';
    const metaNoYear = parseDetailMeta(noYearProdHtml);
    assert.equal(metaNoYear.year, null);
    assert.equal(metaNoYear.directors, 'Mario Rossi');
    // parseDetailMeta con doppia etichetta PRODUZIONE: (prima studio senza anno, poi paese + anno)
    const doubleProdHtml = '<h1>"Brema"</h1><p>PRODUZIONE: Bioskop Film<br>REGIA: Michale Coldewey<br>PRODUZIONE: GERMANIA / USA 1997<br>DURATA: 89 min</p>';
    const metaDouble = parseDetailMeta(doubleProdHtml);
    assert.equal(metaDouble.year, 1997);
    assert.equal(metaDouble.directors, 'Michale Coldewey');
});
