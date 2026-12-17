"""audit.py — LA METRICA CHE NON SI PUO' BARARE (ticket 20).

Perche' esiste. Nel giro 1 un report ha dichiarato «tema in testa 96,5%» quando, con la definizione
che il nome promette, valeva **79,0%**: la metrica si calcolava sulle strutture interne del codice
(`sh.tema`, le keyword che il codice dice di usare), non sul testo che l'utente legge. Questo script
fa il contrario: prende il NOME come lo vede l'utente (`Anime · Dark fantasy`), lo spezza in parti, e
per ogni parte risolve un **predicato sui metadati grezzi** — keyword TMDB del titolo (la matrice
`kw-tfidf`), e per le saghe la collezione TMDB. Mai `sh.tema`, mai `ETICHETTE_KW[nome]` al contrario:
il predicato viene da una TABELLA CONGELATA (`audit-predicati.json`), generata una volta da
`--congela` e poi letta come un dato.

Come si legge un numero:
  · ogni parte del nome e' Vera / Falsa / IGNOTA su ciascuno dei primi 5 titoli serviti;
  · IGNOTO = il titolo non ha nessuna keyword (7,7% del canone): non conta ne' a favore ne' contro,
    e il numero di IGNOTI nei primi 5 e' riportato a parte (ammessi max 2, altrimenti la riga non e'
    valutabile e si dichiara);
  · un nome composto e' vero solo se lo sono ENTRAMBE le parti: si prende il **minimo**;
  · due aggregazioni, stampate insieme perche' dicono due cose diverse:
      «unione»  = qualunque keyword del predicato (la definizione della guardia);
      «stretta» = la keyword piu' specifica del predicato, quella che il nome usa davvero.

Uso:
    py -3 .scratch/tema-prima/audit.py --dump dump-t07c.json            # numeri del dump
    py -3 .scratch/tema-prima/audit.py --dump dump-nuovo.json --dettaglio
    py -3 .scratch/tema-prima/audit.py --congela                        # rigenera la tabella

La tabella congelata: `.scratch/tema-prima/audit-predicati.json` (sha256 nel manifest del report).
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import pathlib
import sys

sys.path.insert(0, "services")

import numpy as np  # noqa: E402

import graph.canon as K  # noqa: E402
from graph.etichette_kw import ETICHETTE_KW, ROLE_FORMATO  # noqa: E402
from graph.tassonomia import TASSONOMIA_36  # noqa: E402
from graph.tassonomia import conferme_del_nome  # noqa: E402
from graph.tassonomia import QUALIFICATORI_PER_LABEL, stato_qualificatore  # noqa: E402

OUT = pathlib.Path(".scratch/tema-prima")
PREDICATI = OUT / "audit-predicati.json"
SEP = " · "
TESTA_N = 5
TESTA_MIN = 3
TESTA_MIN4 = 4          # il cancello del ticket 25: >=4/5
UNKNOWN_MAX = 2


# ----------------------------------------------------------------------------------------------
# 1. LA TABELLA CONGELATA
# ----------------------------------------------------------------------------------------------
def congela() -> pathlib.Path:
    """Scrive la tabella `etichetta -> predicato` una volta sola (poi e' un dato, non una funzione).

    Un'etichetta di mappa ha per predicato la SUA keyword (una sola). Una voce tassonomica ha per
    predicato le sue `keywords` + la `firma`: e' il testo che quella voce dichiara di saper
    riconoscere. Due etichette di mappa con lo stesso testo (es. `Romantico` per `romance` e
    `romantic`) producono un predicato a due keyword: e' corretto, sono due modi di dire la stessa
    cosa e la tabella li tiene insieme.
    """
    pred: dict[str, dict] = {}
    per_etichetta: dict[str, list[str]] = collections.defaultdict(list)
    for kw, etichetta in ETICHETTE_KW.items():
        per_etichetta[etichetta].append(kw)
    for etichetta, kws in per_etichetta.items():
        kws = sorted(set(kws))
        pred[etichetta] = {
            "tipo": "mappa",
            "keywords": kws,
            "primaria": kws[0],
            "formato": bool(set(kws) <= ROLE_FORMATO),
        }
    for entry in TASSONOMIA_36:
        kws = sorted(set(entry.keywords) | set(entry.firma or ()))
        if not kws and not (entry.directors or entry.companies):
            continue
        cur = pred.get(entry.nome)
        if cur is None:
            cur = {
                "tipo": "tassonomia",
                "keywords": kws,
                "primaria": kws[0] if kws else "",
                "formato": False,
            }
            pred[entry.nome] = cur
        else:
            # UNA PAROLA, DUE PREDICATI (ticket 24). Il nome di una voce tassonomica puo' essere
            # anche un'etichetta di mappa: prima la mappa vinceva e le keyword della VOCE andavano
            # perse, cosi' l'audit contava «Horror soprannaturale» con la sola keyword
            # `supernatural horror` mentre il nome dichiara anche `ghost`/`possession` (0/5 invece
            # di 3/5 su 18 righe). Il predicato e' l'unione delle prove che quella parola porta.
            cur["keywords"] = sorted(set(cur.get("keywords") or ()) | set(kws))
            if not cur.get("primaria"):
                cur["primaria"] = cur["keywords"][0] if cur["keywords"] else ""
        # IL CANALE STRUTTURALE (ticket 21): regista e studio sono una prova, e la tabella li porta
        # come DATO congelato come tutto il resto. `direttori`/`studi` sono id TMDB: il verdetto si
        # risolve sui metadati grezzi (DIR nel canone, il sidecar tmdb-studi.json), non sul codice.
        if entry.directors:
            cur["direttori"] = sorted(int(x) for x in entry.directors)
        if entry.companies:
            cur["studi"] = sorted(int(x) for x in entry.companies)
        # IL PREDICATO A FIRMA (ticket 31): le clausole strutturali HARD, congelate come dato.
        if entry.req_genres_any:
            cur["req_genres_any"] = sorted(int(x) for x in entry.req_genres_any)
        if entry.req_genres_all:
            cur["req_genres_all"] = sorted(int(x) for x in entry.req_genres_all)
        if entry.forbid_genres:
            cur["forbid_genres"] = sorted(int(x) for x in entry.forbid_genres)
        if entry.forbid_keywords:
            cur["forbid_keywords"] = sorted(str(x) for x in entry.forbid_keywords)
        if entry.forbid_adulto:
            cur["forbid_adulto"] = True
        if entry.tono_max is not None:
            cur["tono_max"] = float(entry.tono_max)
        if entry.tono_min is not None:
            cur["tono_min"] = float(entry.tono_min)
        # TICKET 31 — la clausola di CO-OCCORRENZA: >= 2 keyword di supporto sul titolo.
        if entry.support_keywords:
            cur["support"] = sorted(str(x) for x in entry.support_keywords)
            cur["min_support"] = int(entry.min_support_hits or 2)
            # le `keywords` della voce NON sono piu' prova diretta: lo e' solo la firma
            cur["keywords"] = sorted(set(entry.firma or ()) | set(k for k in cur.get("keywords") or ()
                                                                  if k in (entry.firma or set())))
    from graph.strutturali import concetti_strutturali  # noqa: E402
    for c in concetti_strutturali():
        kws_c = sorted(set(c.req_keywords_any))
        cur = pred.get(c.nome)
        if cur is None:
            cur = {
                "tipo": "strutturale",
                "keywords": kws_c,
                "primaria": kws_c[0] if kws_c else "",
                "formato": False,
            }
            pred[c.nome] = cur
        else:
            cur["keywords"] = sorted(set(cur.get("keywords") or ()) | set(kws_c))
        if c.directors:
            cur["direttori"] = sorted(set(cur.get("direttori") or ()) | {int(x) for x in c.directors})
        if c.companies:
            cur["studi"] = sorted(set(cur.get("studi") or ()) | {int(x) for x in c.companies})
        if c.req_genres_any:
            cur["req_genres_any"] = sorted(set(cur.get("req_genres_any") or ()) | {int(x) for x in c.req_genres_any})
        if c.req_genres_all:
            cur["req_genres_all"] = sorted(set(cur.get("req_genres_all") or ()) | {int(x) for x in c.req_genres_all})
        if c.forbid_genres:
            cur["forbid_genres"] = sorted(set(cur.get("forbid_genres") or ()) | {int(x) for x in c.forbid_genres})
        if c.forbid_keywords:
            cur["forbid_keywords"] = sorted(set(cur.get("forbid_keywords") or ()) | {str(x) for x in c.forbid_keywords})
        if c.forbid_adulto:
            cur["forbid_adulto"] = True
        if c.anime is not None:
            cur["anime"] = bool(c.anime)
        if c.languages:
            cur["languages"] = sorted(str(x).lower() for x in c.languages)
        if c.forbid_languages:
            cur["forbid_languages"] = sorted(str(x).lower() for x in c.forbid_languages)
        if c.countries:
            cur["countries"] = sorted(str(x).upper() for x in c.countries)
        if c.forbid_countries:
            cur["forbid_countries"] = sorted(str(x).upper() for x in c.forbid_countries)
    PREDICATI.write_text(
        json.dumps({"versione": 2, "nomi": pred}, ensure_ascii=False, indent=1, sort_keys=True),
        encoding="utf-8",
    )
    return PREDICATI


def carica_predicati() -> dict[str, dict]:
    if not PREDICATI.is_file():
        congela()
    return json.loads(PREDICATI.read_text(encoding="utf-8"))["nomi"]


# ----------------------------------------------------------------------------------------------
# 2. IL PREDICATO, SUI METADATI GREZZI
# ----------------------------------------------------------------------------------------------
def parti_del_nome(nome: str) -> list[str]:
    """Il nome come lo legge l'utente, spezzato: `Anime · Dark fantasy (film)` -> due parti."""
    n = str(nome or "").strip()
    for suff in (" (film)", " (serie)"):
        if n.endswith(suff):
            n = n[: -len(suff)]
    return [p.strip() for p in n.split(SEP.strip()) if p.strip()]


def arricchisci(testa: list[dict]) -> list[dict]:
    """Aggiunge a ogni titolo della testa il FATTO STRUTTURALE (ticket 21): regista e studi.

    Il fatto si risolve sui metadati grezzi — `DIR` del canone e il sidecar `tmdb-studi.json` — a
    partire dalla `key` del titolo, che il dump porta gia'. Cosi' la tabella congelata resta un
    dato e i dump vecchi restano leggibili: non si rigenera niente per misurare il canale nuovo.
    """
    DIR = K.metadati().get("DIR")
    ANNO = K.metadati().get("ANNO")
    GEN = K.metadati().get("GENRE_MASK")
    ADU = K.metadati().get("ADULTO")
    ANI = K.metadati().get("ANIME")
    STUDI = K.studi()
    _lp_path = K.DATA / "tmdb-lingue.json"
    _LP = json.loads(_lp_path.read_text(encoding="utf-8")) if _lp_path.is_file() else {}
    try:
        from graph.assi import carica_assi
        _tono = carica_assi()[0]
    except Exception:
        _tono = None
    _keys, row_of, _n, _is_tv = K.titoli()
    out: list[dict] = []
    for t in testa:
        tt = dict(t)
        k_t = str(tt.get("key") or "")
        r = row_of.get(k_t)
        tt["dir"] = int(DIR[r]) if (r is not None and DIR is not None) else 0
        tt["studi"] = list(STUDI.get(int(r), ())) if r is not None else []
        tt["anno"] = int(ANNO[r]) if (r is not None and ANNO is not None) else 0
        tt["tono"] = float(_tono[r]) if (r is not None and _tono is not None) else None
        tt["genere"] = int(GEN[r]) if (r is not None and GEN is not None) else 0
        tt["adulto"] = bool(ADU[r]) if (r is not None and ADU is not None) else False
        tt["anime"] = bool(ANI[r]) if (r is not None and ANI is not None) else None
        _lp_v = _LP.get(k_t) if _LP else None
        tt["lingua"] = (_lp_v[0] if _lp_v and len(_lp_v) > 0 else None) if _LP else None
        tt["paese"] = (_lp_v[1] if _lp_v and len(_lp_v) > 1 else None) if _LP else None
        tt["_has_lp"] = bool(_LP)
        out.append(tt)
    return out


def _struttura_basta(p: dict) -> bool:
    """Il predicato e' di SOLA STRUTTURA (nessuna keyword, nessun regista/studio): ticket 50.

    Gemello di `tassonomia._ProvaTesto.struttura_basta`: un concetto come «Fantascienza e
    avventura» (`req_genres_all={878,12}`) non ha keyword ne' fatti, quindi l'evidenza e' la
    clausola di genere stessa. Senza questa riga l'audit lo dichiarava IGNOTO su ogni titolo
    (0/5 invece di 5/5) — l'artefatto misurava se stesso, non il nome.
    """
    return not (p.get("keywords") or p.get("direttori") or p.get("studi"))


def _ignoto(p: dict, t: dict) -> bool:
    """Il titolo non dice ne' si' ne' no su QUESTA parte: assenza, non negazione.

    Il predicato e' ternario e il canale decide cosa e' "assenza": per una parte che ha solo
    keyword e' l'assenza di keyword (7,7% del canone); per una parte con una prova strutturale
    (ticket 21) e' l'assenza di TUTTE le prove — un titolo senza keyword ma con un regista e' un
    titolo su cui il fatto si puo' leggere, e quindi non e' ignoto.
    """
    if _struttura_basta(p):
        return False
    ha_kw = bool(t.get("kws"))
    if ha_kw:
        return False
    if p.get("direttori") or p.get("studi"):
        return not (int(t.get("dir") or 0) > 0 or bool(t.get("studi")))
    return True


def _fatto(p: dict, t: dict) -> bool:
    """La parte e' provata da un fato strutturale su questo titolo? (ticket 21)"""
    d = int(t.get("dir") or 0)
    if p.get("direttori") and d in set(p["direttori"]):
        return True
    st = set(int(x) for x in (t.get("studi") or ()))
    if p.get("studi") and st & set(p["studi"]):
        return True
    return False


def _clausola_struttura(p: dict, t: dict) -> str:
    """Le clausole strutturali HARD del predicato a firma su un titolo: TRUE / FALSE / UNKNOWN.

    Stessa semantica di `tassonomia._struttura_del_titolo` (ticket 31): un genere obbligatorio che
    il titolo non ha e' un NO esplicito; un titolo senza generi TMDB (`0`) non parla.
    """
    from graph.generi import genere_ids_a_mask
    gen = int(t.get("genere") or 0)
    stato = "TRUE"
    if p.get("req_genres_any"):
        if gen == 0:
            stato = "UNKNOWN"
        elif (gen & genere_ids_a_mask(p["req_genres_any"])) == 0:
            return "FALSE"
    if p.get("req_genres_all") and stato != "UNKNOWN":
        if gen == 0:
            stato = "UNKNOWN"
        elif (gen & genere_ids_a_mask(p["req_genres_all"])) != genere_ids_a_mask(p["req_genres_all"]):
            return "FALSE"
    if p.get("forbid_genres") and gen != 0:
        if (gen & genere_ids_a_mask(p["forbid_genres"])) != 0:
            return "FALSE"
    if p.get("forbid_keywords") and (set(p["forbid_keywords"]) & set(t.get("kws") or ())):
        return "FALSE"
    if p.get("forbid_adulto"):
        if t.get("adulto") is None:
            stato = "UNKNOWN" if stato == "TRUE" else stato
        elif bool(t.get("adulto")):
            return "FALSE"
    ton = t.get("tono")
    if p.get("tono_max") is not None or p.get("tono_min") is not None:
        if ton is None:
            stato = "UNKNOWN" if stato == "TRUE" else stato
        else:
            if p.get("tono_max") is not None and float(ton) > float(p["tono_max"]):
                return "FALSE"
            if p.get("tono_min") is not None and float(ton) < float(p["tono_min"]):
                return "FALSE"
    return stato


def verdetto(parte: str, t: dict, pred: dict[str, dict]) -> str | None:
    """TRUE / FALSE / UNKNOWN per una parte del nome su UN titolo. `None` = predicato ignoto.

    Il predicato e' l'unione delle prove della parte: le keyword dichiarate, e — dal ticket 21 — il
    regista e lo studio; e — dal ticket 31 — la STRUTTURA obbligatoria (genere TMDB, adulto, tono),
    letta su `GENRE_MASK`. `Anime · Dark fantasy` e' vera su un titolo che porta `dark fantasy`;
    *Animazione d'autore* e' vera su Totoro perche' il regista e' Miyazaki, non perche' TMDB abbia
    il tag `hand drawn animation` (non ce l'ha).
    """
    p = pred.get(parte)
    if p is None:
        return None
    _ha_cl = bool(p.get("req_genres_any") or p.get("req_genres_all") or p.get("forbid_genres")
                  or p.get("forbid_keywords") or p.get("forbid_adulto")
                  or p.get("tono_max") is not None or p.get("tono_min") is not None)
    _st = _clausola_struttura(p, t) if _ha_cl else "TRUE"
    if _st == "FALSE":
        return "FALSE"
    if _ignoto(p, t):
        return "UNKNOWN"
    _kws_t = set(t.get("kws") or ())
    _ha_sup = bool(p.get("support")) and len(set(p["support"]) & _kws_t) >= int(p.get("min_support") or 2)
    _ev = (bool(set(p["keywords"]) & _kws_t) or _ha_sup or _fatto(p, t)
           or _struttura_basta(p))
    if not _ev:
        return "FALSE"
    return "TRUE" if _st == "TRUE" else "UNKNOWN"


def verdetto_stretto(parte: str, t: dict, pred: dict[str, dict]) -> str | None:
    """Come sopra, ma con la prova PRIMARIA della parte: la keyword piu' specifica, o il fatto.

    Per una parte che afferma un fatto (regista/studio) non c'e' una "keyword che da' il nome": la
    prova primaria E' il fatto, e la colonna `stretta` lo dice. Per una parte di mappa resta la
    keyword piu' specifica, come prima.
    """
    p = pred.get(parte)
    if p is None:
        return None
    if _ignoto(p, t):
        return "UNKNOWN"
    if p.get("primaria") and p["primaria"] in set(t.get("kws") or ()):
        return "TRUE"
    return "TRUE" if _fatto(p, t) else "FALSE"


# ----------------------------------------------------------------------------------------------
# 3. L'AUDIT
# ----------------------------------------------------------------------------------------------
def _sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def conta_conf(testa: list[dict], parte: str, pred: dict[str, dict], stretto: bool = False) -> tuple[int, int]:
    """(conferme, ignoti) sui primi `TESTA_N` titoli: i FALSI e gli IGNOTI non contano uguale.

    Il QUALIFICATORE STRUTTURALE (ticket 26: «anni '90», «cupi») si valuta su ANNO/tono, non su
    una keyword: stesso predicato del cancello (`tassonomia.stato_qualificatore`).
    """
    if parte in QUALIFICATORI_PER_LABEL:
        q = QUALIFICATORI_PER_LABEL[parte]
        conf = ign = 0
        for t in testa[:TESTA_N]:
            st = stato_qualificatore(q, t.get("anno") or 0, t.get("tono"))
            if st < 0:
                ign += 1
            elif st == 1:
                conf += 1
        return conf, ign
    f = verdetto_stretto if stretto else verdetto
    conferme = ignoti = 0
    for t in testa[:TESTA_N]:
        v = f(parte, t, pred)
        if v is None:
            return 0, TESTA_N          # nome non verificabile: la riga si dichiara fuori
        if v == "TRUE":
            conferme += 1
        elif v == "UNKNOWN":
            ignoti += 1
    return conferme, ignoti


def audita(rows: list[dict], pred: dict[str, dict], dettaglio: bool = False) -> dict:
    COLL = K.metadati().get("COLL")
    keys, row_of, _n, _is_tv = K.titoli()
    cluster = [r for r in rows if not r["mini"] and r.get("size", 0) >= 2]
    out: dict = {
        "righe_totali": len(rows),
        "righe_cluster": len(cluster),
        "righe_con_nome": sum(1 for r in cluster if r["nome_fonte"] not in ("perche_hai_visto", None)),
    }
    per_fonte: dict[str, list[int]] = collections.defaultdict(lambda: [0, 0, 0, 0, 0, 0, 0])
    # [min unione>=3, min stretta>=3, min unione=5, min stretta=5, max unione>=3, max stretta>=3,
    #  min unione>=4 (il cancello del ticket 25)]
    valutabili = non_valutabili = 0
    ignoti_dist = collections.Counter()
    sotto3: list[dict] = []
    sotto4_n = 0
    _MIN4 = 0
    _divergenti: list[dict] = []
    saga_ok = saga_ko = 0
    senza_ripescaggio = [0, 0]     # [>=3/5 con min-unione, valutabili] sulle righe NON ripescate
    senza_ripescaggio4 = [0, 0]    # [>=4/5 con min-unione, valutabili] sulle righe NON ripescate
    nomi_oltre_32 = 0
    # IL BUCO DELLE CONFERME (ticket 24): righe in cui il campo `conferme` del dump NON e' il numero
    # del nome mostrato. Deve essere 0. Qui lo si conta con la STESSA funzione che lo produce, quindi
    # un numero diverso da 0 e' un difetto di produzione, non di misura.
    conf_dump_uguali = conf_dump_diverse = 0
    for r in cluster:
        nome = str(r.get("nome") or "")
        parti = parti_del_nome(nome)
        fonte = str(r.get("nome_fonte") or "?")
        # LA SAGA: il predicato e' la collezione TMDB dei semi, non una keyword.
        if fonte == "saga":
            semi_coll = []
            for s in r.get("semi") or []:
                rr = row_of.get(str(s.get("key") or ""))
                if rr is not None and COLL is not None and int(COLL[rr]) > 0:
                    semi_coll.append(int(COLL[rr]))
            coll = collections.Counter(semi_coll).most_common(1)
            if coll:
                c_id = coll[0][0]
                testa = r.get("testa") or []
                n_c = sum(
                    1 for t in testa[:12]
                    if (lambda rr: rr is not None and int(COLL[rr]) == c_id)(row_of.get(str(t.get("key") or "")))
                )
                if n_c >= 6:
                    saga_ok += 1
                else:
                    saga_ko += 1
        if not parti:
            non_valutabili += 1
            continue
        # nome non risolvibile (fallback «Perché hai visto X», o etichetta non in tabella)
        if r.get("nome_fonte") == "perche_hai_visto" or any(
                p not in pred and p not in QUALIFICATORI_PER_LABEL for p in parti):
            non_valutabili += 1
            continue
        eval_questa = True
        testa = arricchisci(r.get("testa") or [])
        if len(testa) < TESTA_N:
            non_valutabili += 1
            continue
        # IL NUMERO DEL NOME VIENE DALLA FUNZIONE DI PRODUZIONE (ticket 24): la stessa che usano la
        # guardia e il campo `conferme` del dump. Prima l'audit aveva una seconda implementazione
        # della stessa regola (predicato dal tema in tabella), e le due potevano divergere: adesso
        # non possono, perche' non c'e' piu' una seconda implementazione.
        _kws_t = [set(t.get("kws") or ()) for t in testa[:TESTA_N]]
        _dirs_t = [int(t.get("dir") or 0) for t in testa[:TESTA_N]]
        _comps_t = [set(t.get("studi") or ()) for t in testa[:TESTA_N]]
        _anni_t = [int(t.get("anno") or 0) for t in testa[:TESTA_N]]
        _toni_t = [t.get("tono") for t in testa[:TESTA_N]]
        _gen_t = [int(t.get("genere") or 0) for t in testa[:TESTA_N]]
        _ad_t = [bool(t.get("adulto")) for t in testa[:TESTA_N]]
        _ani_t = [t.get("anime") for t in testa[:TESTA_N]] if any(t.get("anime") is not None for t in testa[:TESTA_N]) else None
        _has_lp = any(t.get("_has_lp") for t in testa[:TESTA_N])
        _ling_t = [t.get("lingua") for t in testa[:TESTA_N]] if _has_lp else None
        _paes_t = [t.get("paese") for t in testa[:TESTA_N]] if _has_lp else None
        _amm_anim = bool(r.get("anime")) or None
        _cn = conferme_del_nome(nome, _kws_t, _dirs_t, _comps_t, _anni_t, _toni_t, _gen_t, _ad_t,
                                ammetti_animazione=_amm_anim,
                                testa_anime=_ani_t, testa_lingue=_ling_t, testa_paesi=_paes_t)
        if _cn.canale == "non-risolvibile":
            non_valutabili += 1
            continue
        # la scomposizione per parte serve alle DUE aggregazioni dichiarate qui sotto: la funzione
        # ritorna il `min` (la regola del ticket 20), il `max` si legge parte per parte con la
        # stessa funzione. Nessun secondo predicato: solo lo stesso, applicato a una parola sola.
        _per_parte = tuple(conferme_del_nome(p, _kws_t, _dirs_t, _comps_t, _anni_t, _toni_t,
                                             _gen_t, _ad_t, ammetti_animazione=_amm_anim,
                                             testa_anime=_ani_t, testa_lingue=_ling_t, testa_paesi=_paes_t).conferme
                           for p in parti)
        _dichiarate = int(r.get("conferme", -1))
        if _dichiarate == int(_cn.conferme):
            conf_dump_uguali += 1
        else:
            conf_dump_diverse += 1
            if dettaglio:
                _divergenti.append({"profilo": r["profilo"], "medium": r["medium"],
                                    "nome": nome, "fonte": fonte,
                                    "dichiarate": _dichiarate, "letterale": int(_cn.conferme)})
        conf_u = (_cn.conferme,)
        conf_max = _per_parte
        ign_u = (_cn.ignoti,)
        conf_s, ign_s = zip(*[conta_conf(testa, p, pred, stretto=True) for p in parti])
        ig = max(ign_u)
        if ig > UNKNOWN_MAX:
            non_valutabili += 1
            continue
        valutabili += 1
        ignoti_dist[ig] += 1
        if len(nome) > 32:
            nomi_oltre_32 += 1
        if not r.get("ripescata"):
            senza_ripescaggio[1] += 1
            senza_ripescaggio[0] += int(min(conf_u) >= TESTA_MIN)
            senza_ripescaggio4[1] += 1
            senza_ripescaggio4[0] += int(min(conf_u) >= TESTA_MIN4)
        # DUE AGGREGAZIONI, e il ticket le vuole entrambe dichiarate:
        #   `min` = un composto e' vero solo se lo sono ENTRAMBE le parti (la regola del ticket 20);
        #   `max` = la definizione con cui sono stati calcolati i numeri storici (91,3% / 79,0%),
        #           in cui una parte sola che regge bastava. Non sono la stessa metrica.
        per_fonte[fonte][0] += int(min(conf_u) >= TESTA_MIN)
        per_fonte[fonte][1] += int(min(conf_s) >= TESTA_MIN)
        per_fonte[fonte][2] += int(min(conf_u) >= TESTA_N)
        per_fonte[fonte][3] += int(min(conf_s) >= TESTA_N)
        per_fonte[fonte][6] += int(min(conf_u) >= TESTA_MIN4)
        if min(conf_u) >= TESTA_MIN4:
            _MIN4 += 1
        else:
            sotto4_n += 1
        per_fonte[fonte][4] += int(max(conf_max) >= TESTA_MIN)
        per_fonte[fonte][5] += int(max(conf_s) >= TESTA_MIN)
        u = min(conf_u)
        s = min(conf_s)
        if u < TESTA_MIN:
            sotto3.append({"profilo": r["profilo"], "medium": r["medium"], "nome": nome,
                           "fonte": fonte, "conf": u, "stretto": s,
                           "titoli": [t["titolo"] for t in testa[:TESTA_N]]})
    v = max(valutabili, 1)
    out.update({
        "righe_valutabili": valutabili,
        "righe_non_valutabili": non_valutabili,
        # MIN su tutte le parti (la regola del ticket 20): un composto e' vero se lo sono entrambe.
        "min_unione_3su5_pct": round(100.0 * sum(f[0] for f in per_fonte.values()) / v, 1),
        "min_stretta_3su5_pct": round(100.0 * sum(f[1] for f in per_fonte.values()) / v, 1),
        "min_unione_4su5_pct": round(100.0 * _MIN4 / v, 1),
        "min_unione_4su5_n": _MIN4,
        "sotto_4su5_n": sotto4_n,
        "min_unione_4su5_non_ripescate_pct": round(
            100.0 * senza_ripescaggio4[0] / max(senza_ripescaggio4[1], 1), 1),
        "min_unione_5su5_pct": round(100.0 * sum(f[2] for f in per_fonte.values()) / v, 1),
        "min_stretta_5su5_pct": round(100.0 * sum(f[3] for f in per_fonte.values()) / v, 1),
        # MAX su tutte le parti (la definizione dei numeri storici): qui 88,2% / 79,4% sul giro 2,
        # da confrontare con il 91,3% / 79,0% dichiarato nel brief.
        "max_unione_3su5_pct": round(100.0 * sum(f[4] for f in per_fonte.values()) / v, 1),
        "max_stretta_3su5_pct": round(100.0 * sum(f[5] for f in per_fonte.values()) / v, 1),
        "ignoti_nei_primi5": dict(sorted(ignoti_dist.items())),
        "nomi_oltre_32_chars": nomi_oltre_32,
        "conferme_uguali_al_dump": conf_dump_uguali,
        "conferme_diverse_dal_dump": conf_dump_diverse,
        "min_unione_3su5_non_ripescate_pct": round(
            100.0 * senza_ripescaggio[0] / max(senza_ripescaggio[1], 1), 1),
        "righe_non_ripescate_valutabili": senza_ripescaggio[1],
        "per_fonte": {
            f: {"n": sum(1 for r in cluster if str(r.get("nome_fonte")) == f),
                "min_unione_3su5": c[0], "min_stretta_3su5": c[1],
                "max_unione_3su5": c[4], "max_stretta_3su5": c[5]}
            for f, c in sorted(per_fonte.items())
        },
        "saga_collezione_in_testa_6su12": {"ok": saga_ok, "ko": saga_ko},
    })
    # LA COPERTURA DEI SEMI (ticket 23): per (profilo, medium), quanti semi del profilo finiscono in
    # almeno una riga. Il dump la porta su ogni riga del gruppo; qui si riassume. Prima non c'era e
    # non si vedeva: e' il numero che dice se le righe sono diventate troppo STRETTE.
    _cop: dict[tuple[str, str], tuple[int, int]] = {}
    for r in rows:
        c, t = r.get("semi_profilo_coperti"), r.get("semi_profilo_totali")
        if c is not None and t is not None:
            _cop[(str(r["profilo"]), str(r["medium"]))] = (int(c), int(t))
    if _cop:
        _quote = [c / t for c, t in _cop.values() if t > 0]
        per_medium: dict[str, list[float]] = collections.defaultdict(list)
        for (_p, m_), (c, t) in _cop.items():
            if t > 0:
                per_medium[m_].append(c / t)
        out["semi_coperti_pct_medio"] = round(100.0 * sum(_quote) / max(len(_quote), 1), 1)
        out["semi_coperti_pct_min"] = round(100.0 * min(_quote), 1) if _quote else 0.0
        out["semi_coperti_pct_per_medium"] = {
            m_: round(100.0 * sum(v) / len(v), 1) for m_, v in sorted(per_medium.items())
        }
        out["semi_totali"] = sum(t for _c, t in _cop.values())
        out["semi_coperti"] = sum(c for c, _t in _cop.values())
    # semi_membri incoerente (review 2B: 80/720; deve essere 0)
    if "semi_membri_n" in (cluster[0] if cluster else {}):
        out["semi_membri_incoerenti"] = sum(
            1 for r in cluster if int(r.get("semi_membri_n", -1)) != int(r.get("size", 0))
        )
    # righe con nome < 3/5 (unione) — l'elenco, per poter guardare i casi
    out["sotto_3su5_n"] = len(sotto3)
    if dettaglio:
        out["sotto_3su5"] = sotto3[:40]
        out["conferme_divergenti"] = _divergenti[:40]
    return out


def metriche_giro7(rows: list[dict]) -> dict:
    """Le metriche del giro 7 (ticket 29-30): Purity@12, overlap@12, P_eff per medium.

    · Purity@12 = quota di titoli TRUE sui primi 12 serviti (denominatore = 12 - IGNOTI), con la
      stessa funzione di produzione (`conferme_del_nome`); `tail_leak` = righe con almeno un
      FALSE esplicito nei primi 12;
    · `overlap@12` = titoli condivisi nei primi 12 fra due righe dello stesso (profilo, medium);
      il gate vuole 0 coppie con overlap@12 > 2;
    · `P_eff` = per ogni riga `1 / (1 + somma RBO@20 con le altre righe del gruppo)`, mediana per
      profilo e per medium (la stessa definizione del cruscotto del giro 6);
    · errori di decennio: per ogni riga qualificata, i primi 12 titoli devono stare tutti
      nell'intervallo dichiarato dal qualificatore (ANNO <= 0 = errore).
    """
    cluster = [r for r in rows if not r["mini"] and r.get("size", 0) >= 2]
    purita: list[float] = []
    tail_leak = 0
    non_valutabili = 0
    dec_err = dec_righe = 0
    dec_dettaglio: list[dict] = []
    for r in cluster:
        nome = str(r.get("nome") or "")
        if r.get("nome_fonte") in ("perche_hai_visto", None) or not nome:
            continue
        testa = arricchisci(r.get("testa") or [])
        if len(testa) < 12:
            continue
        _kws = [set(t.get("kws") or ()) for t in testa[:12]]
        _dirs = [int(t.get("dir") or 0) for t in testa[:12]]
        _comps = [set(t.get("studi") or ()) for t in testa[:12]]
        _anni = [int(t.get("anno") or 0) for t in testa[:12]]
        _toni = [t.get("tono") for t in testa[:12]]
        # `conferme_del_nome` guarda i primi `RIGA_TESTA_N` (5) titoli: per la finestra 12 si
        # chiama UNA VOLTA PER TITOLO, con la stessa funzione (un titolo: 1 = vero, 0 = falso,
        # ignoto = senza metadati). Nessun secondo predicato.
        _veri12: list[int] = []
        _amm_anim12 = bool(r.get("anime")) or None
        for _i12 in range(12):
            _gen12 = [int(testa[_i12].get("genere") or 0)] if _i12 < len(testa) else [0]
            _ad12 = [bool(testa[_i12].get("adulto"))] if _i12 < len(testa) else [False]
            _ani12 = [testa[_i12].get("anime")] if (_i12 < len(testa) and testa[_i12].get("anime") is not None) else None
            _hlp12 = _i12 < len(testa) and bool(testa[_i12].get("_has_lp"))
            _ling12 = [testa[_i12].get("lingua")] if _hlp12 else None
            _paes12 = [testa[_i12].get("paese")] if _hlp12 else None
            _cn1 = conferme_del_nome(nome, [_kws[_i12]], [_dirs[_i12]], [_comps[_i12]],
                                     [_anni[_i12]], [_toni[_i12]], _gen12, _ad12,
                                     ammetti_animazione=_amm_anim12,
                                     testa_anime=_ani12, testa_lingue=_ling12, testa_paesi=_paes12)
            if _cn1.canale == "non-risolvibile":
                _veri12.append(-1)
            elif int(_cn1.conferme) == 1:
                _veri12.append(1)
            elif int(_cn1.ignoti) == 1 and int(_cn1.valutabili) == 0:
                _veri12.append(-1)
            else:
                _veri12.append(0)
        _eval = 12 - sum(1 for v in _veri12 if v < 0)
        if _eval <= 0:
            non_valutabili += 1
            continue
        _p = sum(1 for v in _veri12 if v == 1) / float(_eval)
        purita.append(_p)
        if any(v == 0 for v in _veri12):
            tail_leak += 1
        for parte in parti_del_nome(nome):
            q = QUALIFICATORI_PER_LABEL.get(parte)
            if q is None:
                continue
            dec_righe += 1
            _fuori = [i for i in range(12)
                      if int(stato_qualificatore(q, _anni[i], _toni[i])) != 1]
            if _fuori:
                dec_err += len(_fuori)
                dec_dettaglio.append({"profilo": r["profilo"], "medium": r["medium"],
                                      "nome": nome, "fuori": _fuori})
    # overlap@12 e P_eff per (profilo, medium)
    gruppi: dict[tuple[str, str], list[dict]] = collections.defaultdict(list)
    for r in cluster:
        gruppi[(str(r["profilo"]), str(r["medium"]))].append(r)

    def _rbo(a: list, b: list, p: float = 0.85) -> float:
        if not a or not b:
            return 0.0
        k = min(len(a), len(b), 20)
        sa, sb = set(), set()
        ov = 0
        acc = 0.0
        norm = 0.0
        w = 1.0
        for d in range(1, k + 1):
            ia, ib = a[d - 1], b[d - 1]
            if ia == ib:
                ov += 1
            else:
                if ia in sb:
                    ov += 1
                if ib in sa:
                    ov += 1
            sa.add(ia)
            sb.add(ib)
            acc += w * (ov / d)
            norm += w
            w *= p
        return acc / norm if norm > 0 else 0.0

    coppie_oltre2 = 0
    coppie_oltre1 = 0
    n_coppie = 0
    p_eff_profilo: list[float] = []
    p_eff_medium: dict[str, list[float]] = collections.defaultdict(list)
    for (_p, _m), righe in sorted(gruppi.items()):
        if len(righe) < 2:
            continue
        top20 = [list(r.get("top20") or []) for r in righe]
        head12 = [set(t[:12]) for t in top20]
        pe: list[float] = []
        for i in range(len(righe)):
            somma = 0.0
            for j in range(len(righe)):
                if i == j:
                    continue
                ov = len(head12[i] & head12[j])
                n_coppie += 0
                somma += _rbo(top20[i], top20[j])
                if i < j:
                    if ov > 2:
                        coppie_oltre2 += 1
                    if ov > 1:
                        coppie_oltre1 += 1
                    n_coppie += 1
            pe.append(1.0 / (1.0 + somma))
        if pe:
            p_eff_profilo.append(float(np.median(pe)))
            p_eff_medium[_m].append(float(np.median(pe)))
    out = {
        "purity_12_media_pct": round(100.0 * float(np.mean(purita)), 1) if purita else None,
        "purity_12_min_pct": round(100.0 * float(np.min(purita)), 1) if purita else None,
        "purity_12_righe": len(purita),
        "purity_12_non_valutabili": non_valutabili,
        "tail_leak_righe": tail_leak,
        "errore_decennio_titoli": dec_err,
        "decennio_righe_controllate": dec_righe,
        "overlap12_coppie": n_coppie,
        "overlap12_oltre2": coppie_oltre2,
        "overlap12_oltre1": coppie_oltre1,
        "p_eff_mediana_profilo": round(float(np.median(p_eff_profilo)), 2) if p_eff_profilo else None,
        "p_eff_mediana_per_medium": {k: round(float(np.median(v)), 2)
                                      for k, v in sorted(p_eff_medium.items())},
        "pool_mediana_per_profilo": round(float(np.median(
            [len(v) for v in gruppi.values()])), 1) if gruppi else None,
        "pool_min_per_profilo": int(min((len(v) for v in gruppi.values()), default=0)),
    }
    if dec_dettaglio:
        out["decennio_errori"] = dec_dettaglio[:20]
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dump", default=None)
    ap.add_argument("--congela", action="store_true")
    ap.add_argument("--dettaglio", action="store_true")
    a = ap.parse_args()
    if a.congela:
        p = congela()
        print(f"tabella congelata: {p} sha256={_sha256(p)}")
        return 0
    if not a.dump:
        ap.print_help()
        return 2
    path = pathlib.Path(a.dump)
    if not path.is_absolute() and not path.is_file():
        path = OUT / a.dump
    rows = json.loads(path.read_text(encoding="utf-8"))
    pred = carica_predicati()
    m = audita(rows, pred, dettaglio=a.dettaglio)
    m7 = metriche_giro7(rows)
    print(f"=== {path.name} · tabella {PREDICATI.name} sha256={_sha256(PREDICATI)[:16]} ===")
    for k, v in m.items():
        if k in ("sotto_3su5", "per_fonte"):
            continue
        print(f"  {k:38s} {v}")
    print("  --- giro 7 (ticket 29-30) ---")
    for k, v in m7.items():
        print(f"  {k:38s} {v}")
    print("  per_fonte:")
    for f, c in m["per_fonte"].items():
        print(f"    {f:18s} n={c['n']:4d}  min unione>=3/5 {c['min_unione_3su5']:4d}  min stretta {c['min_stretta_3su5']:4d}"
              f"  max unione {c['max_unione_3su5']:4d}  max stretta {c['max_stretta_3su5']:4d}")
    if a.dettaglio:
        print("  righe con nome < 3/5 (unione):")
        for r in m.get("sotto_3su5", []):
            print(f"    {r['profilo']} {r['medium']:6s} {r['nome']!r:42s} conf={r['conf']} stretto={r['stretto']} · "
                  + " | ".join(r["titoli"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
