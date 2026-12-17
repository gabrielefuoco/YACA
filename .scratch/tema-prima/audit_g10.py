"""audit_g10.py — i gate dei ticket 38/39 misurati su un dump (senza toccare il motore)."""
from __future__ import annotations
import collections, json, re, sys
sys.path.insert(0, "services")
import numpy as np
import graph.canon as K
from graph import tassonomia as T

ANIM_BIT = 1 << 16  # placeholder; filled below

def anim_bit():
    from graph.generi import TMDB_GENRE_BITS
    return 1 << TMDB_GENRE_BITS[16]

RE_FACC = re.compile(r"[·]\s*(anni\b[^·]*|recenti)\s*$")

def chiave_nome(nome: str) -> str:
    import unicodedata
    nfkd = unicodedata.normalize("NFKD", str(nome or ""))
    s = "".join(c for c in nfkd if not unicodedata.combining(c)).lower()
    s = re.sub(r"\((film|serie)\)\s*$", "", s).strip()
    s = re.sub(r"^(anime\s*[·:]\s*)", "", s)
    toks = [t for t in re.split(r"[^a-z0-9]+", s) if t and t not in
            {"di","da","del","della","dei","per","con","in","e","d","il","lo","la","i","gli","le","un","una","the","of","a","an"}]
    out = []
    for t in toks:
        if len(t) >= 6 and t[-1] in "aeiou":
            t = t[:-1]
        out.append(t)
    return " ".join(sorted(set(out)))

def declares_animation(nome: str) -> bool:
    n = (nome or "").lower()
    if "anim" in n or "anime" in n:
        return True
    for parte in T.parti_del_nome(nome):
        e = T._voci_per_nome().get(parte)
        if e is not None:
            if getattr(e, "anime", None) is True:
                return True
            rg = getattr(e, "req_genres_any", None) or ()
            if 16 in rg:
                return True
    return False

def broad_naked(nome: str, medium: str) -> bool:
    parti = T.parti_del_nome(nome)
    if len(parti) >= 2:
        return False
    # raw concept name for a single-part name: check broad map by matching label -> kw
    label = parti[0] if parti else ""
    for st in ("movie_live", "movie_anime", "series_live", "series_anime"):
        if not st.startswith(medium):
            continue
        conc = T.broad_specific().get(st) or {}
        for kw, info in conc.items():
            pass
    return False

def main():
    path = sys.argv[1]
    d = json.load(open(path, encoding="utf-8"))
    keys, row_of, n, is_tv = K.titoli()
    m = K.metadati()
    gm = m["GENRE_MASK"]
    ab = anim_bit()
    rows = len(d)
    nominate = sum(1 for r in d if (r.get("nome_fonte") or "") in ("tema","tassonomia","saga"))
    facc = [(r["profilo"], r["medium"], r.get("nome")) for r in d if RE_FACC.search(r.get("nome") or "")]
    # genre16 in rows that do not declare animation
    g16 = []
    for r in d:
        if declares_animation(r.get("nome") or ""):
            continue
        for t in (r.get("testa") or [])[:12]:
            ri = row_of.get(t.get("key"))
            if ri is not None and (int(gm[ri]) & ab):
                g16.append((r["profilo"], r["medium"], r.get("nome"), t.get("titolo")))
                break
    # duplicates per profile (canonical key), cross-medium included
    per_prof = collections.defaultdict(list)
    for r in d:
        per_prof[r["profilo"]].append(r)
    dup = []
    for p, rr in per_prof.items():
        seen = {}
        for r in rr:
            if (r.get("nome_fonte") or "") not in ("tema","tassonomia","saga"):
                continue
            k = chiave_nome(r.get("nome") or "")
            if k in seen:
                dup.append((p, seen[k], r.get("nome"), r["medium"]))
            else:
                seen[k] = r.get("nome")
    # family dup (>2 per profile)
    fam = []
    for p, rr in per_prof.items():
        c = collections.Counter()
        for r in rr:
            if (r.get("nome_fonte") or "") not in ("tema","tassonomia","saga"):
                continue
            c[T.famiglia_semantica(r.get("nome") or "", r.get("concetto") or "")] += 1
        for f, v in c.items():
            if v > 2:
                fam.append((p, f, v))
    # UNKNOWN in top5/top12 computed on kws + predicate (name parts)
    def eval_part(parte, kws, ri):
        pr = T.prova_del_nome(parte)
        if pr is None:
            return 0
        if T.largo_nudo is None:
            return 0
        st = T._struttura_del_titolo(pr, kws_t=set(kws), genere=int(gm[ri]), adulto=bool(m["ADULTO"][ri]),
                                     tono_t=None)
        if st == 0:
            return 0
        ev = bool(pr.kws & set(kws)) or (bool(pr.support) and len(pr.support & set(kws)) >= pr.min_support)
        if ev:
            return 1
        if not kws:
            return -1
        return 0
    unk5 = unk12 = 0
    rows_u5 = rows_u12 = 0
    for r in d:
        if (r.get("nome_fonte") or "") not in ("tema","tassonomia","saga"):
            continue
        parti = T.parti_del_nome(r.get("nome") or "")
        vals = []
        for t in (r.get("testa") or [])[:12]:
            ri = row_of.get(t.get("key"))
            if ri is None:
                vals.append(-1); continue
            vv = []
            for parte in parti:
                if parte in T.QUALIFICATORI_PER_LABEL:
                    q = T.QUALIFICATORI_PER_LABEL[parte]
                    if q.asse == "era":
                        st = T.stato_qualificatore(q, int(m["ANNO"][ri] or 0) if m.get("ANNO") is not None else 0)
                        vv.append(1 if st == 1 else (-1 if st < 0 else 0))
                    else:
                        vv.append(-1)
                    continue
                vv.append(eval_part(parte, t.get("kws") or [], ri))
            v = min(vv) if vv else -1
            vals.append(v)
        u5 = sum(1 for v in vals[:5] if v == -1)
        u12 = sum(1 for v in vals[:12] if v == -1)
        if u5 > 0: rows_u5 += 1
        if u12 > 1: rows_u12 += 1
        unk5 += u5; unk12 += u12
    print(json.dumps({
        "righe": rows, "nominate": nominate,
        "faccette_temporali": len(facc),
        "esempi_faccette": [x[2] for x in facc[:10]],
        "genre16_in_non_animazione": len(g16),
        "esempi_g16": g16[:8],
        "nomi_duplicati_profilo": len(dup), "esempi_dup": dup[:8],
        "famiglie_gt2": len(fam), "esempi_fam": fam[:8],
        "righe_con_unknown_top5": rows_u5, "righe_con_unknown12_gt1": rows_u12,
        "unknown_tot_top5": unk5, "unknown_tot_top12": unk12,
    }, ensure_ascii=False, indent=1))

if __name__ == "__main__":
    main()
