"""struttura.py — chi c'e' davvero in testa: registi e studi dei primi titoli serviti.

Serve al ticket 21 per NON inventare le voci: prima di dichiarare che una voce ha `directors` o
`companies`, si guarda che quei registi/studi compaiano davvero nella testa delle righe.

    py -3 .scratch/tema-prima/struttura.py --reale        # righe del profilo vero
    py -3 .scratch/tema-prima/struttura.py --dump dump-giro3d.json --min 3
"""
from __future__ import annotations

import collections
import json
import pathlib
import sys

sys.path.insert(0, "services")

import numpy as np  # noqa: E402

import graph.canon as K  # noqa: E402

OUT = pathlib.Path(".scratch/tema-prima")
STUDI = json.loads((K.DATA / "tmdb-studi.json").read_text(encoding="utf-8"))["studi"]
NOMI_STUDIO: dict[int, str] = {}


def _nomi_studio() -> dict[int, str]:
    """id -> nome degli studi (dai Parquet, una volta sola: e' solo diagnostica)."""
    global NOMI_STUDIO
    if NOMI_STUDIO:
        return NOMI_STUDIO
    import pandas as pd
    for f in ("movies.parquet", "tv.parquet"):
        p = K.ROOT / ".cache" / "tmdb" / f
        if not p.is_file():
            continue
        df = pd.read_parquet(p, columns=["production_companies"])
        for v in df["production_companies"].to_numpy():
            if not isinstance(v, str) or not v.strip().startswith("["):
                continue
            try:
                for x in json.loads(v):
                    if isinstance(x, dict) and x.get("id"):
                        NOMI_STUDIO.setdefault(int(x["id"]), str(x.get("name") or ""))
            except Exception:
                continue
    return NOMI_STUDIO


def riga(key: str) -> int | None:
    _keys, row_of, _n, _tv = K.titoli()
    return row_of.get(key)


def regista(key: str) -> int:
    r = riga(key)
    if r is None:
        return -1
    return int(np.asarray(K.metadati()["DIR"])[r])


def studi(key: str) -> tuple[int, ...]:
    return tuple(STUDI.get(key) or ())


def stampa_testa(testa: list[dict], titolo_riga: str) -> None:
    nomi = _nomi_studio()
    print(f"\n{titolo_riga}")
    for t in testa[:5]:
        key = str(t.get("key") or "")
        d = regista(key)
        s = [nomi.get(c, str(c)) for c in studi(key)]
        print(f"   {str(t.get('titolo') or key)[:44]:44s} dir={d:8d} studi={s[:3]}")


def main() -> int:
    args = sys.argv[1:]
    if "--reale" in args:
        # ricalcola le righe servite dal profilo vero e stampa la testa
        import time

        from graph.interessi import scaffali
        from graph.servizio import get_engine_v45
        sys.path.insert(0, ".scratch/tema-prima")
        engine = get_engine_v45()
        payload = json.load(open(".scratch/payload_reale.json", encoding="utf-8"))
        adesso = time.time() * 1000.0
        TIT = K.metadati()["TIT"]
        for med, blocco in payload["media"].items():
            m_type = "series" if med == "series" else "movie"
            pref = "tv" if m_type == "series" else "movie"
            semi = []
            for tid in blocco["seeds"]:
                key = f"{pref}:{int(tid)}"
                if key not in engine.row_of:
                    continue
                voce = {"key": key, "tipo": blocco["tipi"].get(tid, "watched"),
                        "plays": float(blocco.get("plays", {}).get(tid, 1.0)), "medium": m_type}
                ts = blocco.get("ultimaVisione", {}).get(tid)
                if ts:
                    voce["eta_giorni"] = max(0.0, (adesso - float(ts)) / 86_400_000.0)
                semi.append(voce)
            righe = scaffali(engine=engine, semi=semi, medium=m_type, n=16, cap=100)
            print(f"\n=== {m_type} · {len(righe)} righe ===")
            for sh in righe:
                testa = [{"key": (t or {}).get("key"),
                          "titolo": str(TIT[engine.row_of[str(t.get('key'))]])
                          if engine.row_of.get(str(t.get("key"))) is not None else None}
                         for t in (sh.titoli or [])]
                stampa_testa(testa, f"{sh.nome!r} fonte={sh.nome_fonte} semi={sh.size}"
                                    f"{' [mini]' if getattr(sh, 'is_miniriga', False) else ''}")
        return 0
    if "--dump" in args:
        path = OUT / args[args.index("--dump") + 1]
        rows = json.loads(path.read_text(encoding="utf-8"))
        for r in rows:
            testa = r.get("testa") or []
            if len(testa) < 5:
                continue
            ds = [regista(str(t.get("key") or "")) for t in testa[:5]]
            cnt = collections.Counter(d for d in ds if d > 0)
            if not cnt:
                continue
            print(f"{r['profilo']:14s} {r['medium']:6s} {r['nome'][:30]:30s} {r['nome_fonte']:16s} "
                  f"dir={[d for d in ds]}  top={cnt.most_common(2)}")
        return 0
    print(__doc__)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
