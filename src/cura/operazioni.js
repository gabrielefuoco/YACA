/**
 * src/cura/operazioni.js
 *
 * LA LISTA CHIUSA DELLE OPERAZIONI DELLA CURA (ticket 12 §2) e la sua validazione
 * strutturale (ticket 15).
 *
 * Perché una lista chiusa: la cura è il linguaggio con cui un agente scrive la home. Ogni
 * operazione in più è una superficie che qualcuno deve capire, validare e compilare; qui
 * c'è il minimo che serve alla prima versione, e nient'altro. La forma di ogni operazione
 * è `{ op: 'riga.rinomina', … }` — il campo discriminante è `op` (scelta nostra, il ticket
 * non lo nominava).
 *
 * Le macro (`riga.sposta`, `riga.unisci`, `riga.separa`) non chiedono niente di nuovo al
 * motore: si risolvono in gruppi dichiarati (ticket 10) usando i semi della home corrente.
 */
const { nanoid } = require('nanoid');
const { LIMITI } = require('./limiti');
const { richiestaNonValida } = require('./errori');

const OPERAZIONI_AMMESSE = Object.freeze([
    'riga.rinomina',
    'riga.stato',
    'riga.ordina',
    'riga.aggiungi',
    'riga.togli',
    'riga.nascondi',
    'riga.semi',
    'riga.semiMotore',
    'riga.sposta',
    'riga.unisci',
    'riga.separa',
    'cura.svuota'
]);
const OPERAZIONI_SET = new Set(OPERAZIONI_AMMESSE);

const CAMPI_PER_OPERAZIONE = Object.freeze({
    'riga.rinomina': ['op', 'rowId', 'nome'],
    'riga.stato': ['op', 'rowId', 'acceso'],
    'riga.ordina': ['op', 'ids'],
    'riga.aggiungi': ['op', 'rowId', 'nome', 'semi'],
    'riga.togli': ['op', 'rowId'],
    'riga.nascondi': ['op', 'rowId', 'nascosto'],
    'riga.semi': ['op', 'rowId', 'aggiungi', 'togli'],
    'riga.semiMotore': ['op', 'rowId', 'aggiungi', 'togli'],
    'riga.sposta': ['op', 'seme', 'da', 'a'],
    'riga.unisci': ['op', 'righe', 'nome'],
    'riga.separa': ['op', 'rowId', 'nome', 'semi'],
    'cura.svuota': ['op']
});

const ID_AGENTE = /^r_[A-Za-z0-9_-]{1,64}$/;

function lunghezzaCaratteri(valore) {
    return Array.from(String(valore)).length;
}

function validaNome(valore, campo = 'nome') {
    if (typeof valore !== 'string' || !valore.trim()) {
        throw richiestaNonValida(`Il campo \`${campo}\` deve essere una stringa non vuota.`);
    }
    const pulito = valore.trim();
    if (lunghezzaCaratteri(pulito) > LIMITI.NOME_RIGA_MAX) {
        throw richiestaNonValida(
            `Il campo \`${campo}\` supera il limite di ${LIMITI.NOME_RIGA_MAX} caratteri.`
        );
    }
    return pulito;
}

function validaRowId(valore, campo = 'rowId') {
    if (typeof valore !== 'string' || !valore.trim()) {
        throw richiestaNonValida(`Il campo \`${campo}\` deve essere un id di riga non vuoto.`);
    }
    const pulito = valore.trim();
    if (pulito.length > 256) {
        throw richiestaNonValida(`Il campo \`${campo}\` è troppo lungo.`);
    }
    return pulito;
}

function validaSeme(valore) {
    if (typeof valore === 'string') {
        const pulito = valore.trim();
        if (/^\d+$/.test(pulito)) {
            const numero = Number(pulito);
            if (!Number.isInteger(numero) || numero <= 0) {
                throw richiestaNonValida('Un seme deve essere un tmdbId intero positivo oppure una chiave tipizzata `movie:<id>` o `tv:<id>`.');
            }
            return numero;
        }
        const match = /^(movie|tv):(\d+)$/.exec(pulito);
        if (match) {
            const id = Number(match[2]);
            if (!Number.isInteger(id) || id <= 0) {
                throw richiestaNonValida(
                    'Formato seme non valido: una chiave tipizzata deve essere `movie:<id>` o `tv:<id>` con id intero positivo.'
                );
            }
            return `${match[1]}:${id}`;
        }
        if (pulito.includes(':')) {
            throw richiestaNonValida(
                `Formato seme non valido (${pulito}): usa \`movie:<id>\` o \`tv:<id>\` (minuscolo, solo cifre dopo i due punti).`
            );
        }
        throw richiestaNonValida('Un seme deve essere un tmdbId intero positivo oppure una chiave tipizzata `movie:<id>` o `tv:<id>`.');
    }
    if (typeof valore !== 'number' || !Number.isInteger(valore) || valore <= 0) {
        throw richiestaNonValida('Un seme deve essere un tmdbId intero positivo oppure una chiave tipizzata `movie:<id>` o `tv:<id>`.');
    }
    return valore;
}

function validaListaSemi(valore, campo) {
    if (!Array.isArray(valore) || valore.length === 0) {
        throw richiestaNonValida(`Il campo \`${campo}\` deve essere una lista non vuota di tmdbId.`);
    }
    if (valore.length > LIMITI.SEMI_PER_RIGA_MAX) {
        throw richiestaNonValida(
            `Il campo \`${campo}\` supera il limite di ${LIMITI.SEMI_PER_RIGA_MAX} semi per riga.`
        );
    }
    const normalizzati = valore.map(validaSeme);
    const visti = new Set();
    for (const seme of normalizzati) {
        if (visti.has(seme)) {
            throw richiestaNonValida(`Il campo \`${campo}\` contiene il seme duplicato ${seme}.`);
        }
        visti.add(seme);
    }
    return normalizzati;
}

/**
 * Validazione stretta per `riga.semiMotore`: accetta SOLO chiavi tipizzate
 * `movie:<id>` / `tv:<id>` (mai numeri nudi, per evitare ambiguità tra film e serie).
 */
function validaListaSemiTipizzati(valore, campo) {
    if (!Array.isArray(valore) || valore.length === 0) {
        throw richiestaNonValida(`Il campo \`${campo}\` deve essere una lista non vuota di chiavi tipizzate \`movie:<id>\` o \`tv:<id>\`.`);
    }
    if (valore.length > LIMITI.SEMI_PER_RIGA_MAX) {
        throw richiestaNonValida(
            `Il campo \`${campo}\` supera il limite di ${LIMITI.SEMI_PER_RIGA_MAX} semi per riga.`
        );
    }
    const normalizzati = valore.map(el => {
        const s = validaSeme(el);
        if (typeof s !== 'string') {
            throw richiestaNonValida(
                `Il campo \`${campo}\` richiede semi tipizzati \`movie:<id>\` o \`tv:<id>\` (ricevuto numero nudo ${s}).`
            );
        }
        return s;
    });
    const visti = new Set();
    for (const seme of normalizzati) {
        if (visti.has(seme)) {
            throw richiestaNonValida(`Il campo \`${campo}\` contiene il seme duplicato ${seme}.`);
        }
        visti.add(seme);
    }
    return normalizzati;
}

function campiSconosciuti(op, ammessi) {
    return Object.keys(op).filter(k => !ammessi.includes(k));
}

function validaOperazioneGrezza(op, indice) {
    if (!op || typeof op !== 'object' || Array.isArray(op)) {
        throw richiestaNonValida(`L'operazione ${indice + 1} deve essere un oggetto.`);
    }
    if (typeof op.op !== 'string' || !OPERAZIONI_SET.has(op.op)) {
        throw richiestaNonValida(
            `Operazione ${indice + 1} sconosciuta: ${op.op === undefined ? '(assente)' : String(op.op)}. ` +
            `Ammesse: ${OPERAZIONI_AMMESSE.join(', ')}.`
        );
    }
    const sconosciuti = campiSconosciuti(op, CAMPI_PER_OPERAZIONE[op.op]);
    if (sconosciuti.length > 0) {
        throw richiestaNonValida(
            `L'operazione ${op.op} non ammette il campo \`${sconosciuti[0]}\`.`
        );
    }
}

/**
 * Valida la struttura e normalizza le operazioni (trim, numeri, rowId generati).
 * Non guarda ancora le righe esistenti: quello è il mestiere di `risoluzione.js`.
 *
 * @param {*} operazioni
 * @returns {Array<object>} operazioni normalizzate (con rowId generati dove mancava)
 */
function validaOperazioniStruttura(operazioni) {
    if (!Array.isArray(operazioni)) {
        throw richiestaNonValida('Il campo `operazioni` deve essere una lista.');
    }
    if (operazioni.length > LIMITI.OPERAZIONI_PER_RICHIESTA_MAX) {
        throw richiestaNonValida(
            `La richiesta supera il limite di ${LIMITI.OPERAZIONI_PER_RICHIESTA_MAX} operazioni.`
        );
    }
    if (operazioni.some(o => o && o.op === 'cura.svuota') && operazioni.length > 1) {
        throw richiestaNonValida('`cura.svuota` deve essere l\'unica operazione della richiesta.');
    }
    // `cura.svuota` è la sentinella di «tutto automatico»: lo stato canonico salvato è la
    // lista vuota (handoff v9 §5), così `GET /cure` non mostra un'operazione fantasma e il
    // limite operazioni non la conta.
    if (operazioni.length === 1 && operazioni[0] && operazioni[0].op === 'cura.svuota') {
        return [];
    }

    const uscite = [];
    const rowIdAggiunti = new Set();
    for (let i = 0; i < operazioni.length; i += 1) {
        const op = operazioni[i];
        validaOperazioneGrezza(op, i);

        switch (op.op) {
            case 'cura.svuota':
                uscite.push({ op: 'cura.svuota' });
                break;
            case 'riga.rinomina':
                uscite.push({
                    op: op.op,
                    rowId: validaRowId(op.rowId),
                    nome: validaNome(op.nome)
                });
                break;
            case 'riga.stato':
                if (typeof op.acceso !== 'boolean') {
                    throw richiestaNonValida('Il campo `acceso` deve essere booleano (true/false).');
                }
                uscite.push({ op: op.op, rowId: validaRowId(op.rowId), acceso: op.acceso });
                break;
            case 'riga.ordina': {
                if (!Array.isArray(op.ids)) {
                    throw richiestaNonValida('Il campo `ids` deve essere una lista di id di riga.');
                }
                if (op.ids.length > LIMITI.RIGHE_PER_PROFILO) {
                    throw richiestaNonValida(
                        `Il campo \`ids\` supera il limite di ${LIMITI.RIGHE_PER_PROFILO} righe per profilo.`
                    );
                }
                const ids = op.ids.map(validaRowId);
                const visti = new Set();
                for (const id of ids) {
                    if (visti.has(id)) {
                        throw richiestaNonValida(`Il campo \`ids\` contiene la riga duplicata ${id}.`);
                    }
                    visti.add(id);
                }
                uscite.push({ op: op.op, ids });
                break;
            }
            case 'riga.aggiungi': {
                let rowId = op.rowId;
                if (rowId === undefined || rowId === null) {
                    do {
                        rowId = `r_${nanoid(10)}`;
                    } while (rowIdAggiunti.has(rowId));
                } else {
                    rowId = validaRowId(rowId);
                    if (!ID_AGENTE.test(rowId)) {
                        throw richiestaNonValida(
                            'Il `rowId` di una riga aggiunta dalla cura deve avere la forma `r_<nanoid>`.'
                        );
                    }
                }
                if (rowIdAggiunti.has(rowId)) {
                    throw richiestaNonValida(`Il rowId ${rowId} è già usato da un'altra riga aggiunta.`);
                }
                rowIdAggiunti.add(rowId);
                uscite.push({
                    op: op.op,
                    rowId,
                    nome: validaNome(op.nome),
                    semi: validaListaSemi(op.semi, 'semi')
                });
                break;
            }
            case 'riga.togli':
                uscite.push({ op: op.op, rowId: validaRowId(op.rowId) });
                break;
            case 'riga.nascondi': {
                let nascosto = true;
                if (op.nascosto !== undefined) {
                    if (typeof op.nascosto !== 'boolean') {
                        throw richiestaNonValida('Il campo `nascosto` deve essere booleano (true/false).');
                    }
                    nascosto = op.nascosto;
                }
                uscite.push({ op: op.op, rowId: validaRowId(op.rowId), nascosto });
                break;
            }
            case 'riga.semi': {
                const haAggiungi = op.aggiungi !== undefined;
                const haTogli = op.togli !== undefined;
                if (!haAggiungi && !haTogli) {
                    throw richiestaNonValida('`riga.semi` richiede almeno un campo fra `aggiungi` e `togli`.');
                }
                const aggiungi = haAggiungi ? validaListaSemi(op.aggiungi, 'aggiungi') : [];
                const togli = haTogli ? validaListaSemi(op.togli, 'togli') : [];
                if (aggiungi.length === 0 && togli.length === 0) {
                    throw richiestaNonValida('`riga.semi` richiede almeno un seme da aggiungere o togliere.');
                }
                uscite.push({ op: op.op, rowId: validaRowId(op.rowId), aggiungi, togli });
                break;
            }
            case 'riga.semiMotore': {
                const haAggiungi = op.aggiungi !== undefined;
                const haTogli = op.togli !== undefined;
                if (!haAggiungi && !haTogli) {
                    throw richiestaNonValida('`riga.semiMotore` richiede almeno un campo fra `aggiungi` e `togli`.');
                }
                const aggiungi = haAggiungi
                    ? (Array.isArray(op.aggiungi) && op.aggiungi.length === 0 ? [] : validaListaSemiTipizzati(op.aggiungi, 'aggiungi'))
                    : [];
                const togli = haTogli
                    ? (Array.isArray(op.togli) && op.togli.length === 0 ? [] : validaListaSemiTipizzati(op.togli, 'togli'))
                    : [];
                if (aggiungi.length === 0 && togli.length === 0) {
                    throw richiestaNonValida('`riga.semiMotore` richiede almeno un seme da aggiungere o togliere.');
                }
                // Omette gli array vuoti così un round-trip GET -> PUT resta pulito.
                const opNorm = { op: op.op, rowId: validaRowId(op.rowId) };
                if (aggiungi.length > 0) opNorm.aggiungi = aggiungi;
                if (togli.length > 0) opNorm.togli = togli;
                uscite.push(opNorm);
                break;
            }
            case 'riga.sposta': {
                const da = validaRowId(op.da, 'da');
                const a = validaRowId(op.a, 'a');
                if (da === a) {
                    throw richiestaNonValida('`riga.sposta` richiede due righe diverse (`da` e `a`).');
                }
                uscite.push({ op: op.op, seme: validaSeme(op.seme), da, a });
                break;
            }
            case 'riga.unisci': {
                if (!Array.isArray(op.righe) || op.righe.length !== 2) {
                    throw richiestaNonValida('`riga.unisci` richiede esattamente due id in `righe`.');
                }
                const righe = op.righe.map(validaRowId);
                if (righe[0] === righe[1]) {
                    throw richiestaNonValida('`riga.unisci` richiede due righe diverse.');
                }
                uscite.push({
                    op: op.op,
                    righe,
                    nome: validaNome(op.nome)
                });
                break;
            }
            case 'riga.separa':
                uscite.push({
                    op: op.op,
                    rowId: validaRowId(op.rowId),
                    nome: validaNome(op.nome),
                    semi: validaListaSemi(op.semi, 'semi')
                });
                break;
            default:
                throw richiestaNonValida('Operazione non gestita.');
        }
    }
    return uscite;
}

/**
 * Tutti i semi esplicitamente nominati dalle operazioni (numeri tmdbId oppure chiavi
 * tipizzate `movie:<id>`/`tv:<id>`): sono i soli che vanno verificati contro l'indice.
 */
function raccogliSemiDalleOperazioni(operazioni) {
    const riferimenti = new Set();
    const aggiungi = (s) => {
        if (typeof s === 'string') riferimenti.add(s);
        else riferimenti.add(Number(s));
    };
    for (const op of Array.isArray(operazioni) ? operazioni : []) {
        if (op.op === 'riga.aggiungi' || op.op === 'riga.separa') {
            for (const s of op.semi || []) aggiungi(s);
        } else if (op.op === 'riga.semi' || op.op === 'riga.semiMotore') {
            for (const s of [...(op.aggiungi || []), ...(op.togli || [])]) aggiungi(s);
        } else if (op.op === 'riga.sposta') {
            aggiungi(op.seme);
        }
    }
    return riferimenti;
}

/**
 * Normalizza le operazioni lette dal DB omettendo gli array vuoti di `riga.semiMotore`,
 * così cure salvate in precedenza con `togli: []` / `aggiungi: []` escono pulite.
 */
function compattaOperazioniInLettura(operazioni) {
    if (!Array.isArray(operazioni)) return [];
    return operazioni.map(op => {
        if (!op || op.op !== 'riga.semiMotore') return op;
        const copia = { op: op.op, rowId: op.rowId };
        if (Array.isArray(op.aggiungi) && op.aggiungi.length > 0) copia.aggiungi = op.aggiungi;
        if (Array.isArray(op.togli) && op.togli.length > 0) copia.togli = op.togli;
        return copia;
    });
}

module.exports = {
    OPERAZIONI_AMMESSE,
    CAMPI_PER_OPERAZIONE,
    validaOperazioniStruttura,
    raccogliSemiDalleOperazioni,
    compattaOperazioniInLettura,
    validaNome,
    validaRowId,
    validaSeme,
    validaListaSemi,
    validaListaSemiTipizzati,
    ID_AGENTE
};
