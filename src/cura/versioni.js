/**
 * src/cura/versioni.js
 *
 * Le versioni in testa a ogni risposta dell'agente: i nomi veri del `/health` del grafo
 * (`artefatto`, `ricetta`) salvati con la home corrente. Si leggono da Mongo, mai dal
 * motore: il percorso di lettura non lo chiama. Nessun id opaco di compilazione: le
 * istantanee di profilo non esistono più (handoff v7).
 */
function isoData(valore) {
    if (!valore) return null;
    const d = valore instanceof Date ? valore : new Date(valore);
    return Number.isFinite(d.getTime()) ? d.toISOString() : null;
}

function versioniDi({ living = null, ultima = null, forzata = null } = {}) {
    const base = forzata || living?.versioni || ultima?.versioni || null;
    return {
        artefatto: base?.artefatto ?? null,
        ricetta: base?.ricetta ?? null
    };
}

module.exports = { isoData, versioniDi };
