"""gate_g13.py — i gate del giro 13, blocco A (ticket 47 e 48) misurati sul dump.

    py -3 .scratch/tema-prima/gate_g13.py [dump-g13a.json]

NON usa `conferme_del_nome` per le clausole: riscrive le clausole del ticket su una tabella
PROPRIA e le valuta sui metadati grezzi (`GENRE_MASK`, `ANIME`, `ADULTO`, `tmdb-lingue.json`
con TUTTI i paesi, keyword TF-IDF). Due numeri:
  A. violazioni INDIPENDENTI delle clausole strette (per parte di nome) su TUTTA la lista servita;
  B. `0 FALSE` sull'INTERA `sh.titoli` di tutte le righe (qui con `conferme_del_nome`, la stessa
     funzione dell'audit, perche' il nome puo' essere qualunque delle 198 etichette del banco);
  C. i gate di accettazione: 0 US nei concetti nazionali, 0 non-asiatici in BL, 0 righe
     `Anime · Dal manga` / `Shōnen · leggeri` / `Nazismo`, 0 duplicati nelle famiglie;
  D. le 20 SBAGLIATE del giro 12 (`verdetti_g12.json`) e le righe BUONE sparite.
"""
from __future__ import annotations

import collections
import json
import pathlib
import sys

sys.path.insert(0, "services")

import numpy as np  # noqa: E402
import graph.canon as K  # noqa: E402
from graph.generi import genere_ids_a_mask  # noqa: E402
from graph.strutturali import _keyword_del_canone  # noqa: E402
from graph import tassonomia as T  # noqa: E402

OUT = pathlib.Path(".scratch/tema-prima")


def _maschera(ids) -> int:
    return int(genere_ids_a_mask(sorted(int(x) for x in ids)))


ASIA_BL = {"ja", "th", "ko", "zh", "tw", "vi", "ph"}

# Le clausole del ticket 47/48 riscritte qui, indipendenti dal codice di produzione.
# (nome -> dict di clausole). `None` = clausola non applicabile.
CLAUSOLE: dict[str, dict] = {
    "Commedie britanniche": dict(
        paesi={"GB"}, vieta_paesi={"US"}, lingue={"en"}, generi_any=_maschera({35}),
        vieta_generi=_maschera({16, 27, 53, 80, 9648})),
    "Poliziesco britannico": dict(
        paesi={"GB"}, vieta_paesi={"US"}, lingue={"en"}, generi_any=_maschera({80, 9648}),
        vieta_generi=_maschera({16, 35, 878, 10765, 14, 27}),
        kw_any={"detective", "police", "police investigation", "murder investigation",
                "scotland yard", "crime investigation", "inspector", "serial killer"}),
    "Drammi francesi": dict(
        paesi={"FR"}, vieta_paesi={"US", "CA"}, lingue={"fr"}, generi_any=_maschera({18}),
        vieta_generi=_maschera({16, 27, 28, 35, 80})),
    "Nordic noir": dict(
        paesi={"SE", "NO", "DK", "FI", "IS"}, vieta_paesi={"US"},
        generi_any=_maschera({80, 53, 9648}), vieta_generi=_maschera({16, 35, 27})),
    "Thriller spagnoli": dict(
        paesi={"ES"}, vieta_paesi={"US"}, lingue={"es"}, generi_any=_maschera({53, 80, 9648}),
        vieta_generi=_maschera({16, 35})),
    "Thriller coreani": dict(
        lingue={"ko"}, vieta_paesi={"US"}, generi_any=_maschera({53, 80, 9648}),
        vieta_generi=_maschera({16, 35})),
    "Horror giapponese": dict(
        lingue={"ja"}, vieta_paesi={"US"}, generi_any=_maschera({27}),
        vieta_generi=_maschera({16, 35}), vieta_kw={"kaiju", "giant monster", "monster movie"}),
    "K-drama romantici": dict(
        lingue={"ko"}, vieta_paesi={"US"}, generi_any=_maschera({18, 35}),
        kw_any={"romance", "love", "first love", "melodrama"},
        vieta_generi=_maschera({16, 27, 80, 9648}),
        vieta_kw={"boys' love (bl)", "gay romance"}),
    "Boys' Love (BL)": dict(
        lingue=ASIA_BL, kw_any={"boys' love (bl)"}, vieta_kw={"lesbian", "lesbian romance"}),
    "Documentari sportivi": dict(
        generi_any=_maschera({99}),
        vieta_kw={"filmmaking", "film director", "cinema", "actor", "actress", "biography",
                  "music"}),
    "Fantasmi": dict(
        kw_any={"ghost"},
        vieta_kw={"christmas", "christmas eve", "scrooge", "charles dickens", "holiday"}),
    "Clown": dict(kw_any={"clown", "killer clown", "evil clown"}, generi_any=_maschera({27, 53})),
    "Commedie natalizie": dict(
        generi_all=_maschera({35}), vieta_generi=_maschera({16, 27, 53, 80, 18, 10770}),
        kw_any={"christmas", "christmas eve", "santa claus"}),
    "Zombie": dict(
        kw_any={"zombie", "zombie apocalypse"}, vieta_generi=_maschera({10751, 35}),
        vieta_kw={"witch", "demon", "evil spirit", "possession", "anthology"}),
    "Commedia satirica": dict(
        generi_any=_maschera({35}),
        vieta_kw={"spoof", "parody", "slapstick comedy"}),
}

# I concetti per cui il ticket chiede «0 titoli US» / «0 non asiatici»
NAZIONALI = ("Commedie britanniche", "Poliziesco britannico", "Drammi francesi",
             "Nordic noir", "Thriller spagnoli")


def main() -> int:
    args = sys.argv[1:]
    dump_p = OUT / (args[0] if args else "dump-g13a.json")
    rows = json.loads(dump_p.read_text(encoding="utf-8"))
    base = json.loads((OUT / "dump-ver46.json").read_text(encoding="utf-8"))
    verd12 = json.loads((OUT / "verdetti_g12.json").read_text(encoding="utf-8"))

    keys, row_of, n, is_tv = K.titoli()
    m = K.metadati()
    GM = np.asarray(m["GENRE_MASK"], dtype=np.uint32)
    ANI = np.asarray(m["ANIME"], dtype=bool)
    ADU = np.asarray(m["ADULTO"], dtype=bool)
    DIR = m.get("DIR")
    STUDI = K.studi()
    side = json.loads((K.DATA / "tmdb-lingue.json").read_text(encoding="utf-8"))
    kwn, Xkw = _keyword_del_canone()
    inv = {v: k for k, v in kwn.items()}
    _cache_kw: dict[int, set[str]] = {}

    def kws_of(r: int) -> set[str]:
        if r not in _cache_kw:
            s, e = Xkw.indptr[r], Xkw.indptr[r + 1]
            _cache_kw[r] = {inv[int(x)] for x in Xkw.indices[s:e]}
        return _cache_kw[r]

    def dati(key: str):
        r = row_of.get(key)
        if r is None:
            return None
        r = int(r)
        v = side.get(key) or [None, []]
        return dict(r=r, g=int(GM[r]), ani=bool(ANI[r]), adu=bool(ADU[r]),
                    lang=str(v[0] or "").lower(), paesi=set(v[1] or ()),
                    kws=kws_of(r),
                    dir=int(DIR[r]) if DIR is not None else 0,
                    studi=set(int(x) for x in (STUDI.get(r) or ())))

    def viola(nome: str, d: dict) -> list[str]:
        c = CLAUSOLE.get(nome)
        if c is None:
            return []
        out = []
        g = d["g"]
        if "paesi" in c and not (d["paesi"] & c["paesi"]):
            out.append(f"paesi={sorted(d['paesi'])}")
        if "vieta_paesi" in c and (d["paesi"] & c["vieta_paesi"]):
            out.append(f"paesi_vietati={sorted(d['paesi'] & c['vieta_paesi'])}")
        if "lingue" in c and (not d["lang"] or d["lang"] not in c["lingue"]):
            out.append(f"lingua={d['lang']!r}")
        if "generi_any" in c and g != 0 and (g & c["generi_any"]) == 0:
            out.append("generi_any")
        if "generi_all" in c and g != 0 and (g & c["generi_all"]) != c["generi_all"]:
            out.append("generi_all")
        if "vieta_generi" in c and g != 0 and (g & c["vieta_generi"]) != 0:
            out.append("vieta_generi")
        if "kw_any" in c and not (d["kws"] & c["kw_any"]):
            out.append("kw_any")
        if "vieta_kw" in c and (d["kws"] & c["vieta_kw"]):
            out.append(f"vieta_kw={sorted(d['kws'] & c['vieta_kw'])}")
        return out

    def serviti_di(r: dict) -> list:
        """La lista servita: `serviti` (dump g13) o, per i dump vecchi, `top20`."""
        return list(r.get("serviti") or r.get("top20") or [])

    print(f"=== dump: {dump_p} — {len(rows)} righe")
    print(f"    serviti: {sum(len(serviti_di(r)) for r in rows):,} titoli "
          f"(testa[:12]: {12 * len(rows):,})")

    # ---------------- A. violazioni indipendenti su TUTTA la lista servita ----------------
    viol: dict[str, list] = collections.defaultdict(list)
    n_parole = 0
    for r in rows:
        for parte in [p.strip() for p in str(r["nome"]).split(" · ") if p.strip()]:
            if parte not in CLAUSOLE:
                continue
            n_parole += 1
            for pos, key in enumerate(serviti_di(r)):
                d = dati(str(key))
                if d is None:
                    continue
                v = viola(parte, d)
                if v:
                    viol[parte].append((r["profilo"], r["nome"], pos, key, v))
    print(f"\n=== A — violazioni INDIPENDENTI delle clausole (tabella propria, metadati grezzi)")
    print(f"    parti di nome con clausola: {n_parole} righe-parti")
    tot_v = sum(len(x) for x in viol.values())
    for k, v in sorted(viol.items()):
        print(f"    {k:24s} {len(v):4d} violazioni  es. {v[0][3] if v else '-'}")
    print(f"    TOTALE violazioni: {tot_v} (gate: 0)")

    # ---------------- B. 0 FALSE sull'INTERA sh.titoli (conferme_del_nome) ----------------
    falsi = []
    n_tit = 0
    for r in rows:
        nome = str(r["nome"])
        if r.get("nome_fonte") not in ("tema", "tassonomia", "saga"):
            continue
        for pos, key in enumerate(serviti_di(r)):
            d = dati(str(key))
            if d is None:
                continue
            n_tit += 1
            cn = T.conferme_del_nome(
                nome, [d["kws"]], [d["dir"]], [d["studi"]],
                testa_generi=[d["g"]], testa_adulto=[d["adu"]],
                ammetti_animazione=(bool(r.get("anime")) or None),
                testa_anime=[d["ani"]], testa_lingue=[d["lang"]],
                testa_paesi=[tuple(sorted(d["paesi"]))],
            )
            if int(cn.conferme) == 0 and not (int(cn.ignoti) == 1 and int(cn.valutabili) == 0):
                falsi.append((r["profilo"], nome, pos, key))
    print(f"\n=== B — 0 FALSE sull'INTERA sh.titoli (tutte le posizioni, non solo i primi 12)")
    print(f"    titoli serviti valutati: {n_tit:,} · FALSE: {len(falsi)} (gate: 0)")
    for f in falsi[:10]:
        print("    FALSE:", f)

    # ---------------- C. gate di accettazione ----------------
    print("\n=== C — gate di accettazione")
    for nome_c in NAZIONALI:
        righe_c = [r for r in rows if nome_c in [p.strip() for p in r["nome"].split(" · ")]]
        con_us = [(r["profilo"], r["nome"], k) for r in righe_c
                  for k in serviti_di(r)
                  if (dati(str(k)) or {}).get("paesi", set()) & {"US"}]
        print(f"    {nome_c:24s} righe {len(righe_c):3d} · titoli con US: {len(con_us)} (gate: 0)")
    righe_bl = [r for r in rows if "Boys' Love (BL)" in [p.strip() for p in r["nome"].split(" · ")]]
    non_asia = [(r["profilo"], k) for r in righe_bl for k in serviti_di(r)
                if ((dati(str(k)) or {}).get("lang") or "") not in ASIA_BL]
    print(f"    Boys' Love (BL)          righe {len(righe_bl):3d} · titoli non asiatici: "
          f"{len(non_asia)} (gate: 0)")
    vietati = ("Anime · Dal manga", "Dal manga", "Shōnen · leggeri", "Nazismo",
               "Occupazione nazista")
    righe_v = [r for r in rows if any(v == r["nome"] or v in str(r["nome"]).split(" · ")
                                      for v in vietati)]
    print(f"    righe con nome vietato: {len(righe_v)} (gate: 0) {[r['nome'] for r in righe_v][:5]}")

    per = collections.defaultdict(list)
    for r in rows:
        per[r["profilo"]].append(r)
    dup_fam = []
    for prof, rr in per.items():
        fam = collections.Counter(T.famiglia_semantica(r["nome"]) for r in rr)
        fam_med = collections.Counter((T.famiglia_semantica(r["nome"]), r["medium"]) for r in rr)
        for k, v in fam.items():
            if v > 2:
                dup_fam.append((prof, k, v))
        for k, v in fam_med.items():
            if v > 1:
                dup_fam.append((prof, k, v))
    chiavi_dup = []
    for prof, rr in per.items():
        ck = [T.chiave_nome_canonica(r["nome"]) for r in rr]
        if len(ck) != len(set(ck)):
            chiavi_dup.append(prof)
    print(f"    famiglie oltre il tetto: {len(dup_fam)} (gate: 0) {dup_fam[:5]}")
    print(f"    profili con chiave canonica duplicata: {len(chiavi_dup)} (gate: 0)")

    # ---------------- D. le SBAGLIATE del giro 12 e le BUONE sparite ----------------
    def _pid(r):
        return str(int(str(r["profilo"]).split("_")[0]))

    def _testa(r):
        return tuple(sorted(str(t.get("key") or "") for t in (r.get("testa") or [])[:12]))

    idx_new = collections.defaultdict(list)
    idx_old = collections.defaultdict(list)
    for r in rows:
        idx_new[(_pid(r), str(r["nome"]))].append(r)
    for r in base:
        idx_old[(_pid(r), str(r["nome"]))].append(r)

    verd_by = {}
    for v in verd12["righe"]:
        verd_by.setdefault((str(int(v["profilo"])), str(v["nome"])), []).append(v["v"])

    sbag = [v for v in verd12["righe"] if v["v"] == "S"]
    print(f"\n=== D — le {len(sbag)} SBAGLIATE del giro 12")
    chiuse = 0
    for s in sorted(sbag, key=lambda x: (x["profilo"], x["nome"])):
        k = (str(int(s["profilo"])), str(s["nome"]))
        ora = idx_new.get(k) or []
        prima = idx_old.get(k) or []
        if not ora:
            esito = "SPARITA"
        elif sorted(_testa(x) for x in ora) != sorted(_testa(x) for x in prima):
            esito = "CAMBIATA"
        else:
            esito = "INVARIATA"
        if esito != "INVARIATA":
            chiuse += 1
        print(f"    P{int(s['profilo']):02d} «{s['nome']}» -> {esito}")
    print(f"    chiuse (sparite o cambiate): {chiuse}/{len(sbag)} (gate: >= 16)")

    print("\n=== D2 — righe del giro 12 NON piu' presenti (per nome), con verdetto")
    perse = []
    for k, rr in sorted(idx_old.items()):
        if k not in idx_new:
            verd = "/".join(verd_by.get(k, ["?"]))
            perse.append((k[0], k[1], verd, len(rr)))
    perse.sort(key=lambda x: (x[2], int(x[0]), x[1]))
    cnt = collections.Counter(x[2] for x in perse)
    print(f"    righe (profilo, nome) sparite: {len(perse)} · per verdetto g12: {dict(cnt)}")
    for p in perse:
        print(f"      P{int(p[0]):02d} «{p[1]}» [{p[2]}]")
    nuove = [k for k in sorted(idx_new) if k not in idx_old]
    print(f"\n=== D3 — righe (profilo, nome) NUOVE: {len(nuove)}")
    for k in nuove:
        print(f"      P{int(k[0]):02d} «{k[1]}»")

    print("\n=== E — latenza e determinismo")
    ms = [r["ms"] for r in rows]
    print(f"    latenza media/chiamata: {np.mean(ms):.1f} ms · mediana {np.median(ms):.1f} "
          f"· max {max(ms):.1f} (gate: <= 1300 ms di media)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
