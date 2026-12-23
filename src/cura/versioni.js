/**
 * src/cura/versioni.js
 *
 * Le versioni in testa a ogni risposta dell'agente (spec §5): i nomi veri del `/health`
 * del grafo (`artefatto`, `ricetta`) più l'id dell'istantanea viva, presente solo quando
 * esiste (ticket 09). Si leggono da Mongo (le istantanee le hanno salvate), mai dal motore:
 * il percorso di lettura non lo chiama.
 */
function isoData(valore) {
    if (!valore) return null;
    const d = valore instanceof Date ? valore : new Date(valore);
    return Number.isFinite(d.getTime()) ? d.toISOString() : null;
}

function versioniDi({ living = null, ultima = null, forzata = null } = {}) {
    const base = forzata || living?.versioni || ultima?.versioni || null;
    const versioni = {
        artefatto: base?.artefatto ?? null,
        ricetta: base?.ricetta ?? null
    };
    if (living?.id) versioni.istantanea = String(living.id);
    return versioni;
}

module.exports = { isoData, versioniDi };
