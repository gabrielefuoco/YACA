// Rifetch mirato degli utenti usati dalle fixture pytest (persi con .cache il 09/12/2026).
const fs = require('fs'), path = require('path');
for (const line of fs.readFileSync('secrets.env', 'utf8').split(/\r?\n/)) {
    const m = line.match(/^([A-Z_0-9]+)=(.*)$/); if (m) process.env[m[1]] = m[2];
}
const CACHE = path.join('.cache', 'trakt', 'users');
const H = { 'Content-Type': 'application/json', 'trakt-api-version': '2',
            'trakt-api-key': process.env.TRAKT_CLIENT_ID, 'User-Agent': 'yaca-users/1.0' };
const sleep = ms => new Promise(r => setTimeout(r, ms));
const UTENTI = (process.env.USERS || 'warnok,sangam456,carverclan').split(',');
async function scarica(utente, tipo) {
    const out = [];
    for (let page = 1; page <= 40; page++) {
        const url = `https://api.trakt.tv/users/${utente}/history/${tipo}?page=${page}&limit=100&extended=full`;
        const r = await fetch(url, { headers: H });
        if (r.status === 404) return null;
        if (!r.ok) { console.log(`  ${utente}/${tipo}: HTTP ${r.status} a pagina ${page}`); break; }
        const j = await r.json();
        if (!Array.isArray(j) || j.length === 0) break;
        out.push(...j);
        if (j.length < 100) break;
        await sleep(350);
    }
    return out;
}
(async () => {
    fs.mkdirSync(CACHE, { recursive: true });
    for (const u of UTENTI) {
        for (const tipo of ['movies', 'shows']) {
            const file = path.join(CACHE, `${tipo === 'movies' ? 'movie' : 'show'}-${u}.json`);
            const dati = await scarica(u, tipo);
            if (dati === null) { console.log(`  ${u}: utente inesistente su Trakt`); continue; }
            fs.writeFileSync(file, JSON.stringify(dati));
            console.log(`  ${path.basename(file)}: ${dati.length} voci (${(fs.statSync(file).size / 1024).toFixed(0)} KB)`);
            await sleep(350);
        }
    }
    process.exit(0);
})().catch(e => { console.error('ERR', e.message); process.exit(1); });
