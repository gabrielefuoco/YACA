"""risolvi.py — risolve NOMI in id TMDB (registi e studi) leggendo i dati, non la memoria.

Ticket 21: gli id dei registi non si scrivono a memoria, si leggono dal canone. Il canone ha `DIR`
(id TMDB del primo regista) ma non il nome; i Parquet grezzi hanno `{"id": 608, "name": "Hayao
Miyazaki"}`. Qui si tiene solo la coppia che il CANONE puo' sostenere: un id compare se e' davvero
il `DIR` di almeno un titolo del canone.

    py -3 .scratch/tema-prima/risolvi.py                       # elenca i candidati curati
    py -3 .scratch/tema-prima/risolvi.py --nome "Hayao Miyazaki"
"""
from __future__ import annotations

import json
import pathlib
import sys

sys.path.insert(0, "services")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import graph.canon as K  # noqa: E402

ROOT = K.ROOT
NOMI = [
    "Hayao Miyazaki", "Isao Takahata", "Satoshi Kon", "Makoto Shinkai", "Mamoru Hosoda",
    "Gorō Miyazaki", "Hiromasa Yonebayashi", "Masaaki Yuasa", "Naoko Yamada", "Katsuhiro Otomo",
    "Satoshi Kon", "Michael Dudok de Wit", "Nora Twomey", "Tomm Moore",
    "Christopher Nolan", "Denis Villeneuve", "David Fincher", "Quentin Tarantino", "Martin Scorsese",
    "Ridley Scott", "Steven Spielberg", "James Cameron", "Alfonso Cuarón", "Bong Joon-ho",
    "Park Chan-wook", "Wong Kar-wai", "Pedro Almodóvar", "Aki Kaurismäki", "Wes Anderson",
    "Paul Thomas Anderson", "Ari Aster", "Robert Eggers", "Jordan Peele", "Greta Gerwig",
    "Chloé Zhao", "Yorgos Lanthimos", "Lars von Trier", "Terrence Malick", "Hayao Miyazaki",
    "Sergio Leone", "Stanley Kubrick", "Akira Kurosawa", "Federico Fellini", "Ingmar Bergman",
    "Andrej Tarkovskij", "Jean-Luc Godard", "François Truffaut", "Alfred Hitchcock", "Billy Wilder",
    "Vittorio De Sica", "Roberto Rossellini", "Luchino Visconti", "Michelangelo Antonioni",
    "Sofia Coppola", "Jane Campion", "Lynne Ramsay", "Céline Sciamma", "Kathryn Bigelow",
]


def _id_nome(colonne: tuple[str, ...]) -> dict[int, str]:
    """id -> nome, dai Parquet grezzi (solo le colonne che servono; le serie usano `created_by`)."""
    out: dict[int, str] = {}
    for f in ("movies.parquet", "tv.parquet"):
        p = ROOT / ".cache" / "tmdb" / f
        if not p.is_file():
            continue
        disponibili = set(pd.read_parquet(p).columns)
        colonna = next((c for c in colonne if c in disponibili), None)
        if colonna is None:
            continue
        df = pd.read_parquet(p, columns=[colonna])
        for v in df[colonna].to_numpy():
            if not isinstance(v, str) or not v.strip().startswith("["):
                continue
            try:
                voci = json.loads(v)
            except Exception:
                continue
            for x in voci:
                if isinstance(x, dict) and x.get("id") is not None:
                    out.setdefault(int(x["id"]), str(x.get("name") or ""))
    return out


def registi() -> dict[int, str]:
    nomi = _id_nome(("directors", "created_by"))
    dirs = np.asarray(K.metadati()["DIR"])
    presenti = {int(d) for d in np.unique(dirs) if int(d) > 0}
    return {i: n for i, n in nomi.items() if i in presenti}


def studi() -> dict[int, str]:
    nomi = _id_nome(("production_companies",))
    return nomi


def _titoli_con(idregista: int, quanti: int = 8) -> list[str]:
    dirs = np.asarray(K.metadati()["DIR"])
    tit = K.metadati()["TIT"]
    righe = np.flatnonzero(dirs == idregista)
    return [str(tit[int(r)]) for r in righe[:quanti]]


def _titoli_studio(cid: int, quanti: int = 8) -> list[str]:
    keys, row_of, _n, _is_tv = K.titoli()
    studio = json.loads((K.DATA / "tmdb-studi.json").read_text(encoding="utf-8"))["studi"]
    tit = K.metadati()["TIT"]
    out = []
    for k, v in studio.items():
        if v and cid in v and k in row_of:
            out.append(str(tit[row_of[k]]))
            if len(out) >= quanti:
                break
    return out


def main() -> int:
    args = sys.argv[1:]
    if "--nome" in args:
        nome = args[args.index("--nome") + 1].lower()
        r = {i: n for i, n in registi().items() if nome in n.lower()}
        s = {i: n for i, n in studi().items() if nome in n.lower()}
        print("registi (con almeno un titolo nel canone):")
        for i, n in sorted(r.items()):
            print(f"  {i:8d} {n:32s} · {_titoli_con(i, 4)}")
        print("studi (nei Parquet):")
        for i, n in sorted(s.items()):
            print(f"  {i:8d} {n:32s} · {_titoli_studio(i, 4)}")
        return 0
    reg = registi()
    stu = studi()
    print(f"registi con almeno un titolo nel canone: {len(reg):,}")
    print(f"studi distinti nei Parquet: {len(stu):,}")
    visti: set[int] = set()
    for nome in sorted(set(NOMI)):
        cand = [(i, n) for i, n in reg.items() if n.lower() == nome.lower()]
        if not cand:
            cand = [(i, n) for i, n in reg.items() if nome.lower() in n.lower()]
        for i, n in cand[:2]:
            if i in visti:
                continue
            visti.add(i)
            righe = _titoli_con(i, 4)
            print(f"  REGISTA {nome:28s} id={i:8d} · {len(_titoli_con(i, 999)):4d} titoli · {righe}")
        if not cand:
            print(f"  REGISTA {nome:28s} NON NEL CANONE (nessun titolo con DIR = {nome})")
    for nome in ("Studio Ghibli", "Pixar", "Aardman", "Laika"):
        cand = [(i, n) for i, n in stu.items() if nome.lower() == n.lower()]
        for i, n in cand[:1]:
            print(f"  STUDIO  {nome:28s} id={i:8d} · {_titoli_studio(i, 4)}")
        if not cand:
            print(f"  STUDIO  {nome:28s} NON NEI PARQUET")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
